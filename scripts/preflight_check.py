"""Pre-flight check: test every configured free provider for real and record what works.

    python scripts/preflight_check.py              # full check
    python scripts/preflight_check.py --max-models 1

For each LLM provider it lists the models, then asks the candidates to pull vacancy
counts out of a Tenglish owner reply ("2 sharing lo rendu, 3 sharing full ayipoyindi").
A model must return the right numbers (2 and 0), not just respond. The fastest
correct model per provider is saved to runtime/active_providers.json, which the
routers read.

Network calls: read-only (GET model lists, chat completions, Supabase SELECTs,
Telegram getMe). Nothing is written to Supabase or sent to Telegram users.
Secrets are never printed.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RUNTIME_DIR, Settings, save_active_providers  # noqa: E402
from app.core.llm_router import (  # noqa: E402
    PROVIDER_BASE_URLS, LLMError, LLMProvider, LLMRouter,
)
from app.core.stt_router import STTRouter, local_whisper_available  # noqa: E402
from app.core.numbers import normalize_numbers  # noqa: E402
from app.core.tts_router import TTSRouter  # noqa: E402
from app.core.validator import _audit  # noqa: E402
from app.integrations.tenent_client import TenentClient, TenentError  # noqa: E402

# Preferred models, best first. Only ones the provider actually lists are tried.
CANDIDATES = {
    "nvidia": [
        "meta/llama-3.3-70b-instruct",
        "nvidia/llama-3.3-nemotron-super-49b-v1",
        "qwen/qwen3-next-80b-a3b-instruct",
        "mistralai/mistral-small-24b-instruct",
        "google/gemma-3-27b-it",
        "meta/llama-3.1-8b-instruct",
    ],
    "groq": [
        "llama-3.3-70b-versatile",
        "openai/gpt-oss-20b",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "llama-3.1-8b-instant",
    ],
    "gemini": ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"],
    "ollama": [],  # whatever is installed locally
}

VARIANTS = ["2 Sharing AC", "3 Sharing Non-AC"]
PROBE_MESSAGES = [
    {"role": "system", "content": (
        "You extract hostel bed vacancy counts from what a hostel owner said on a phone call. "
        "The owner may speak English, Telugu, Hindi or a mix (Tenglish). "
        "Telugu numbers: okati=1, rendu=2, moodu=3, nalugu=4, aidu=5. 'full' or 'full ayipoyindi' = 0. "
        f"Room variants: {VARIANTS}. "
        'Reply with ONLY a JSON object: {"counts": {"<variant label exactly as given>": <integer or null>}}'
    )},
    # normalised exactly like the live engine does before the LLM sees it ("rendu" -> 2, "full ..." -> "0 (full)")
    {"role": "user", "content": "Owner said: \"" + normalize_numbers(
        "2 sharing lo rendu beds unnayi, 3 sharing full ayipoyindi", "te") + "\""},
]
EXPECTED = {"2 Sharing AC": 2, "3 Sharing Non-AC": 0}

TTS_SAMPLES = {
    "te-IN": "నమస్తే సార్, రెండు షేరింగ్ లో రెండు బెడ్లు ఖాళీగా ఉన్నాయా?",
    "en-IN": "Namaste sir, how many beds are vacant in two sharing right now?",
}


@dataclass
class Check:
    area: str
    name: str
    status: str  # PASS / WARN / SKIP / FAIL
    detail: str = ""


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    active: dict = field(default_factory=lambda: {"llm": {}, "stt": {}, "tts": {}})

    def add(self, area: str, name: str, status: str, detail: str = "") -> None:
        self.checks.append(Check(area, name, status, detail))
        icon = {"PASS": "✅", "WARN": "⚠️ ", "SKIP": "⏭️ ", "FAIL": "❌"}[status]
        print(f"  {icon} {status:<4} {area:<9} {name:<38} {detail}", flush=True)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def extraction_correct(parsed: dict) -> bool:
    counts = parsed.get("counts", parsed)
    if not isinstance(counts, dict):
        return False
    got = {_norm(k): v for k, v in counts.items()}
    for label, want in EXPECTED.items():
        value = got.get(_norm(label))
        try:
            if value is None or int(value) != want:
                return False
        except (TypeError, ValueError):
            return False
    return True


# ---------------------------------------------------------------------------- LLM
async def list_models(client: httpx.AsyncClient, name: str, s: Settings) -> list[str]:
    if name == "ollama":
        r = await client.get(f"{s.ollama_base_url}/api/tags", timeout=5)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    key = {"nvidia": s.nvidia_api_key, "groq": s.groq_api_key, "gemini": s.gemini_api_key}[name]
    r = await client.get(f"{PROVIDER_BASE_URLS[name]}/models",
                         headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code} listing models: {r.text[:120]}")
    return [m["id"].removeprefix("models/") for m in r.json().get("data", [])]


def choose_candidates(name: str, available: list[str], s: Settings, limit: int) -> list[str]:
    if s.model_overrides.get(name):
        return [s.model_overrides[name]]
    if name == "ollama":
        # biggest local model first (qwen2.5:7b before qwen2.5:1.5b)
        def size(m: str) -> float:
            hit = re.search(r"(\d+(?:\.\d+)?)b", m.lower())
            return float(hit.group(1)) if hit else 0.0
        return sorted(available, key=size, reverse=True)[:limit]
    avail = set(available)
    return [m for m in CANDIDATES[name] if m in avail][:limit]


async def check_llm_provider(client: httpx.AsyncClient, name: str, s: Settings, report: Report, limit: int) -> None:
    keyed = {"nvidia": s.nvidia_api_key, "groq": s.groq_api_key, "gemini": s.gemini_api_key}
    if name != "ollama" and not keyed.get(name):
        report.add("LLM", name, "SKIP", f"no {name.upper()}_API_KEY in .env")
        report.active["llm"][name] = {"ok": False, "reason": "no key"}
        return
    try:
        available = await list_models(client, name, s)
    except Exception as exc:
        reason = "not running (start with `ollama serve`)" if name == "ollama" else str(exc)[:140]
        report.add("LLM", name, "SKIP" if name == "ollama" else "FAIL", reason)
        report.active["llm"][name] = {"ok": False, "reason": reason}
        return

    candidates = choose_candidates(name, available, s, limit)
    if not candidates:
        report.add("LLM", name, "FAIL", f"key works ({len(available)} models) but none of the preferred models are listed; "
                                        f"set {name.upper()}_MODEL")
        report.active["llm"][name] = {"ok": False, "reason": "no candidate model"}
        return

    base = f"{s.ollama_base_url}/v1" if name == "ollama" else PROVIDER_BASE_URLS[name]
    results = []
    for model in candidates:
        provider = LLMProvider(name, base, model, keyed.get(name, ""), timeout=90 if name == "ollama" else 40)
        router = LLMRouter([provider], client=client)
        try:
            parsed, res = await router.chat_json(PROBE_MESSAGES, max_tokens=200)
            ok = extraction_correct(parsed)
            results.append((ok, res.latency_ms, model, parsed))
            report.add("LLM", f"{name}: {model}", "PASS" if ok else "WARN",
                       f"{res.latency_ms} ms" + ("" if ok else f" — wrong Tenglish answer: {parsed}"))
        except LLMError as exc:
            report.add("LLM", f"{name}: {model}", "FAIL", exc.attempts[0].split(": ", 1)[-1][:120])

    if not results:
        report.active["llm"][name] = {"ok": False, "reason": "all candidates failed"}
        return
    results.sort(key=lambda r: (not r[0], r[1]))  # correct first, then fastest
    ok, latency, model, _ = results[0]
    report.active["llm"][name] = {"ok": True, "model": model, "latency_ms": latency, "tenglish_ok": ok,
                                  "tested": [r[2] for r in results]}


# ---------------------------------------------------------------------------- speech
async def check_tts_stt(s: Settings, report: Report) -> None:
    samples_dir = RUNTIME_DIR / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    tts = TTSRouter()
    audio: dict[str, bytes] = {}
    for lang, text in TTS_SAMPLES.items():
        try:
            res = await tts.synthesize(text, language=lang)
            path = samples_dir / f"tts_{lang}.mp3"
            path.write_bytes(res.audio)
            audio[lang] = res.audio
            report.add("TTS", f"edge-tts {res.voice}", "PASS", f"{res.latency_ms} ms, {len(res.audio)//1024} KB → {path}")
            report.active["tts"][lang] = {"ok": True, "voice": res.voice}
        except Exception as exc:
            report.add("TTS", f"edge-tts {lang}", "FAIL", str(exc)[:140])
            report.active["tts"][lang] = {"ok": False, "reason": str(exc)[:140]}

    stt = STTRouter(s)
    if not stt.providers:
        report.add("STT", "groq / faster-whisper", "SKIP",
                   "no GROQ_API_KEY and faster-whisper not installed — speech-to-text unavailable")
        report.active["stt"] = {"ok": False, "reason": "no provider"}
        return
    for lang, data in audio.items():
        try:
            res = await stt.transcribe(data, f"tts_{lang}.mp3", language=lang)
            report.add("STT", f"{res.provider} {res.model} ({lang})", "PASS", f"{res.latency_ms} ms → {res.text[:70]!r}")
            report.active["stt"] = {"ok": True, "provider": res.provider, "model": res.model}
        except Exception as exc:
            report.add("STT", f"round-trip {lang}", "FAIL", str(exc)[:140])
    report.active["stt"].setdefault("ok", False)
    if not local_whisper_available():
        report.add("STT", "faster-whisper (offline fallback)", "SKIP", "optional: pip install faster-whisper")


# ---------------------------------------------------------------------------- Tenent
TENENT_CONTRACT = {
    "supabase/migrations/001_initial_schema.sql": [
        "create table listings", "create table listing_variants", "stock_count", "expires_at",
        "last_confirmed_at", "telegram_chat_id", "contact_phone", "meta",
    ],
    "supabase/migrations/005_admin_rpcs.sql": ["admin_confirm_listing"],
    "supabase/migrations/008_snapshot_v2.sql": ["build_snapshot"],
    "src/lib/listing-service.ts": ["applyOwnerAction", "set_stock", "tryRebuild"],
}


def check_tenent_repo(s: Settings, report: Report) -> None:
    repo = Path(s.tenent_env_file).parent
    if not (repo / "supabase").is_dir():
        report.add("Tenent", "repo", "FAIL", f"not found at {repo} (set TENENT_ENV_FILE)")
        return
    missing = []
    for rel, needles in TENENT_CONTRACT.items():
        text = (repo / rel).read_text(errors="ignore") if (repo / rel).is_file() else ""
        missing += [f"{rel}: {n}" for n in needles if n not in text]
    if missing:
        report.add("Tenent", "schema contract", "FAIL", "missing: " + ", ".join(missing))
    else:
        report.add("Tenent", "schema contract", "PASS", f"{repo.name}: listings/variants/confirm RPC/snapshot all present")
    report.add("Tenent", ".env secrets reuse", "PASS" if s.tenent_env_loaded else "SKIP",
               "Supabase/Telegram read from Tenent .env" if s.tenent_env_loaded else "Tenent .env not found")


async def check_supabase(client: httpx.AsyncClient, s: Settings, report: Report) -> None:
    if not (s.supabase_url and s.supabase_service_role_key):
        report.add("Supabase", "connection", "SKIP", "SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY not set")
        return
    h = {"apikey": s.supabase_service_role_key, "Authorization": f"Bearer {s.supabase_service_role_key}"}
    rest = f"{s.supabase_url}/rest/v1"
    try:
        r = await client.get(f"{rest}/listings", params={"select": "id", "status": "eq.active", "limit": "1"},
                             headers={**h, "Prefer": "count=exact"}, timeout=15)
        if r.status_code >= 400:
            report.add("Supabase", "read listings", "FAIL", f"HTTP {r.status_code}: {r.text[:120]}")
            return
        active = r.headers.get("content-range", "*/?").split("/")[-1]
        report.add("Supabase", "read listings", "PASS", f"{active} active listings")

        r = await client.get(f"{rest}/listing_variants", params={"select": "stock_count,meta", "limit": "1000"},
                             headers=h, timeout=15)
        rows = r.json() if r.status_code < 400 else []
        with_cap = sum(1 for v in rows if isinstance(v.get("meta"), dict) and v["meta"].get("total_beds"))
        status = "PASS" if rows and with_cap == len(rows) else "WARN"
        report.add("Supabase", "variants with meta.total_beds", status,
                   f"{with_cap}/{len(rows)} — the rest use DEFAULT_MAX_BEDS_PER_VARIANT={s.default_max_beds_per_variant} for the bounds check")

        missing = []
        tables = ("automation_call_jobs", "automation_call_logs", "automation_call_reviews", "automation_opt_outs",
                  "automation_onboarding_jobs", "automation_onboarding_call_logs")
        for table in tables:
            r = await client.get(f"{rest}/{table}", params={"select": "*", "limit": "0"}, headers=h, timeout=15)
            if r.status_code >= 400:
                missing.append(table)
        if missing:
            report.add("Supabase", "automation_* tables", "WARN",
                       f"missing {', '.join(missing)}: run migrations/001 and 002 in the SQL Editor, then enable RLS")
        else:
            report.add("Supabase", "automation_* tables", "PASS", f"all {len(tables)} present")
    except httpx.HTTPError as exc:
        report.add("Supabase", "connection", "FAIL", str(exc)[:140])


async def check_telegram(client: httpx.AsyncClient, s: Settings, report: Report) -> None:
    if not s.telegram_bot_token:
        report.add("Telegram", "getMe", "SKIP", "TELEGRAM_BOT_TOKEN not set")
        return
    try:
        r = await client.get(f"https://api.telegram.org/bot{s.telegram_bot_token}/getMe", timeout=10)
        body = r.json()
        if body.get("ok"):
            report.add("Telegram", "getMe", "PASS", f"@{body['result'].get('username')}")
        else:
            report.add("Telegram", "getMe", "FAIL", body.get("description", f"HTTP {r.status_code}"))
    except httpx.HTTPError as exc:
        report.add("Telegram", "getMe", "FAIL", str(exc)[:140])


async def check_tenent_api(client: httpx.AsyncClient, s: Settings, report: Report) -> None:
    report.add("Caller", "CALLER_PEPPER (phone hashing)", "PASS" if s.caller_pepper else "WARN",
               "" if s.caller_pepper else "not set: real calls refuse to run without it")
    report.add("Caller", "GOOGLE_MAPS_API_KEY (lead phone lookup)", "PASS" if s.google_maps_api_key else "SKIP",
               f"set; capped at {s.places_daily_cap}/day (not called here, to save quota)" if s.google_maps_api_key
               else "needed only for onboarding real leads")
    if not s.caller_shared_secret:
        report.add("Tenent API", "/api/internal/caller", "SKIP", "CALLER_SHARED_SECRET not set")
        return
    try:
        amenities = await TenentClient.from_settings(s, client=client).amenities()
        report.add("Tenent API", "signed GET /amenities", "PASS", f"{len(amenities)} amenities, HMAC accepted")
    except TenentError as exc:
        hint = {404: "endpoints not deployed yet (Tenent side)", 401: "secret differs from Tenent's Cloudflare Secret"}
        report.add("Tenent API", "signed GET /amenities", "FAIL", hint.get(exc.status, str(exc)[:120]))


async def check_auditor(s: Settings, report: Report) -> None:
    """Layer 4 must tell a right claim from a wrong one, or every call would pass (or fail) blindly."""
    chain = [n for n in s.llm_provider_order if report.active["llm"].get(n, {}).get("ok")]
    if not chain:
        report.add("Validator", "Layer-4 auditor", "SKIP", "no working LLM")
        return
    from app.core.llm_router import build_providers
    llm = LLMRouter(build_providers(s, report.active))
    tr = [{"role": "caller", "text": "How many beds are free in 2 Sharing AC and 3 Sharing Non-AC?"},
          {"role": "owner", "text": "two sharing has 2 beds, three sharing is full"},
          {"role": "caller", "text": "Let me confirm: 2 Sharing AC: 2 beds free, 3 Sharing Non-AC: full. Is that correct?"},
          {"role": "owner", "text": "yes correct"}]
    right, _ = await _audit(llm, tr, "- 2 Sharing AC: 2 beds free now\n- 3 Sharing Non-AC: full (0 beds free)", None)
    wrong, info = await _audit(llm, tr, "- 2 Sharing AC: 5 beds free now\n- 3 Sharing Non-AC: full (0 beds free)", None)
    ok = right is not None and wrong is not None and right >= 0.8 > wrong
    report.add("Validator", f"Layer-4 auditor ({info.get('provider')}/{info.get('model')})", "PASS" if ok else "WARN",
               f"right claim {right}, wrong claim {wrong}" + ("" if ok else " — auditor does not separate them"))


# ---------------------------------------------------------------------------- main
async def main(limit: int) -> int:
    s = Settings.load()
    report = Report()
    print(f"\nautomation_caller pre-flight — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
    started = time.perf_counter()

    check_tenent_repo(s, report)
    async with httpx.AsyncClient() as client:
        for name in s.llm_provider_order:
            await check_llm_provider(client, name, s, report, limit)
        await check_tts_stt(s, report)
        await check_supabase(client, s, report)
        await check_telegram(client, s, report)
        await check_tenent_api(client, s, report)

    llm_ok = [n for n in s.llm_provider_order if report.active["llm"].get(n, {}).get("ok")]
    report.active["llm_chain"] = llm_ok
    await check_auditor(s, report)
    report.active["generated_at"] = datetime.now(timezone.utc).isoformat()
    path = save_active_providers(report.active)

    counts = {k: sum(c.status == k for c in report.checks) for k in ("PASS", "WARN", "SKIP", "FAIL")}
    print(f"\n  {counts['PASS']} pass · {counts['WARN']} warn · {counts['SKIP']} skip · {counts['FAIL']} fail "
          f"({time.perf_counter() - started:.1f}s)")
    if llm_ok:
        chain = " → ".join(f"{n} ({report.active['llm'][n]['model']})" for n in llm_ok)
        print(f"  LLM chain: {chain}")
    print(f"  Saved: {path}\n")

    tts_ok = any(v.get("ok") for v in report.active["tts"].values())
    tenglish_ok = [n for n in llm_ok if report.active["llm"][n].get("tenglish_ok")]
    if tenglish_ok and tts_ok:
        print("  READY: an LLM reads Tenglish correctly and TTS works")
        return 0
    if llm_ok and tts_ok:
        print("  PARTIAL: an LLM answers, but none got the Tenglish vacancy test right.\n"
              "  Add a free NVIDIA_API_KEY or GROQ_API_KEY to .env and re-run.")
    else:
        print("  NOT READY: need at least one working LLM and TTS")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-models", type=int, default=3, help="models to probe per provider (default 3)")
    sys.exit(asyncio.run(main(ap.parse_args().max_models)))
