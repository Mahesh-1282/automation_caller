"""The caller's scheduler: fetch who is due from Tenent, check the rules, call.

    # Whole pipeline against a fake Tenent with scripted owners (no keys needed):
    python scripts/run_scheduler.py --fake-tenent --lang te
    python scripts/run_scheduler.py --fake-tenent --lang hi --voice        # with edge-tts + Whisper

    # Against the real Tenent (needs CALLER_SHARED_SECRET + the /api/internal/caller endpoints):
    python scripts/run_scheduler.py --dry-run          # who is due, and whether the rules allow a call now
    python scripts/run_scheduler.py --loop 900         # every 15 min inside the window (needs a phone transport)

Real owners can only be called through a telephony transport (M5: Exotel/Plivo
with a DLT-registered 140-series number for onboarding, 1600-series for refresh).
Until then the real mode stops after --dry-run instead of pretending to dial.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import demo  # noqa: E402
from app.config import RUNTIME_DIR, Settings  # noqa: E402
from app.core.llm_router import LLMRouter  # noqa: E402
from app.integrations.fake_tenent import FakeTenent  # noqa: E402
from app.integrations.tenent_client import TenentClient, TenentError  # noqa: E402
from app.privacy import mask, phone_hash, to_e164  # noqa: E402
from app.runner import policy  # noqa: E402
from app.runner.onboarding import run_onboarding  # noqa: E402
from app.runner.refresh import run_refresh  # noqa: E402
from app.store import JsonStore, open_store  # noqa: E402
from app.transports.base import ScriptedOwner  # noqa: E402


def _print_result(kind: str, res: dict) -> None:
    keep = {k: v for k, v in res.items() if k not in ("data", "counts") or kind == "refresh"}
    print(f"  → {kind}: {json.dumps(keep, ensure_ascii=False, default=str)}")


async def fake_run(lang: str, voice: bool) -> int:
    settings = Settings.load()
    settings.caller_pepper = settings.caller_pepper or "demo-pepper"
    secret = "demo-secret-" + "x" * 52
    listing, lead = demo.demo_listing(lang), demo.demo_lead(lang)
    tenent = FakeTenent(secret, listings=[listing], leads=[lead])
    client = TenentClient("https://tenent.test", secret, client=tenent.client(), backoff=0)
    run_dir = RUNTIME_DIR / "demo" / datetime.now().strftime("%Y%m%d-%H%M%S")
    store = JsonStore(run_dir / "store.json")
    llm = LLMRouter.from_settings(settings)
    now = policy.into_window(datetime.now(timezone.utc))  # pretend it is inside the calling window
    print(f"LLM chain: {' → '.join(f'{p.name}/{p.model}' for p in llm.providers)}")
    print(f"Simulated time: {now.isoformat()}  |  store: {store.path}")

    tts = stt = None
    if voice:
        from app.core.stt_router import STTRouter
        from app.core.tts_router import TTSRouter
        from app.transports.voice_sim import VoiceOwner
        tts, stt = TTSRouter(), STTRouter(settings)
        if not stt.providers:
            print("No STT provider (GROQ_API_KEY or faster-whisper); using text only")
            voice = False

    def owner(lines, sub):
        if voice:
            return VoiceOwner(lines, lang, tts, stt, run_dir / sub)
        return ScriptedOwner(lines)

    ok = True
    print("\n━━ due-refresh")
    for item in await client.due_refresh(limit=50):
        o = owner(demo.REFRESH_OWNER[lang], "refresh")
        res = await run_refresh(item, owner=o, llm=llm, tenent=client, store=store, settings=settings, now=now)
        _print_result("refresh", res)
        if voice:
            print(f"  🎧 {await o.finish(o.heard[-1] if o.heard else None)}")
        ok &= res["decision"] == "auto_updated"
    print(f"  Tenent now shows: {[(v['label'], v['stock_count']) for v in tenent.listings[listing['listing_id']]['variants']]}"
          f", last_confirmed_at={tenent.listings[listing['listing_id']].get('last_confirmed_at')}")

    print("\n━━ due-onboarding")
    for ld in await client.due_onboarding(limit=30):
        o = owner(demo.ONBOARDING_OWNER[lang], "onboarding")
        res = await run_onboarding(ld, owner=o, llm=llm, tenent=client, store=store, settings=settings,
                                   phone_override=demo.DEMO_PHONE_LEAD, display_name_override=demo.DEMO_PG_NAME[lang],
                                   now=now)
        _print_result("onboarding", res)
        if voice:
            print(f"  🎧 {await o.finish(o.heard[-1] if o.heard else None)}")
        ok &= res["decision"] == "onboarded"
        if res.get("listing_id"):
            created = tenent.created[res["listing_id"]]
            print(f"  Tenent created a {created['status']} listing: {created['pg_name']} | rooms {created['rooms']}")
            print(f"  claim link for the owner: {res['claim_url']}")

    (run_dir / "fake_tenent_state.json").write_text(json.dumps(
        {"listings": tenent.listings, "created": tenent.created, "leads": tenent.leads, "reviews": tenent.reviews},
        indent=2, ensure_ascii=False, default=str))
    print(f"\n{'✅' if ok else '❌'} demo run {'passed' if ok else 'had problems'}. Logs: {run_dir}")
    return 0 if ok else 1


async def real_run(dry_run: bool, loop_every: int | None) -> int:
    settings = Settings.load()
    missing = [k for k, v in (("CALLER_SHARED_SECRET", settings.caller_shared_secret),
                              ("CALLER_PEPPER", settings.caller_pepper)) if not v]
    if missing:
        print(f"Missing in .env: {', '.join(missing)} (see .env.example)")
        return 2
    client = TenentClient.from_settings(settings)
    store = open_store(settings)
    print(f"Tenent: {settings.tenent_base_url} | store: {store.kind} | transport: {settings.transport}")
    while True:
        now = datetime.now(timezone.utc)
        if not policy.in_window(now):
            print(f"Outside the calling window; next window opens {policy.into_window(now).isoformat()}")
        try:
            refresh = await client.due_refresh(limit=50)
            leads = await client.due_onboarding(limit=30)
        except TenentError as exc:
            print(f"Tenent API not reachable: {exc}\n(Are the /api/internal/caller endpoints deployed and is "
                  "CALLER_SHARED_SECRET set as a Cloudflare Secret on Tenent?)")
            return 3
        print(f"Due: {len(refresh)} refresh, {len(leads)} onboarding leads")
        for item in refresh:
            phone = to_e164(item.get("phone_e164") or "")
            allowed, why = (policy.can_call(store, phone_e164=phone, phone_hash=phone_hash(phone, settings.caller_pepper),
                                            now=now) if phone else (False, "no_phone"))
            print(f"  refresh {item['listing_id']} {mask(phone or '')} {item.get('language_pref')}: "
                  f"{'CALL' if allowed else 'skip'} ({why})")
        for ld in leads:
            print(f"  onboarding {ld['lead_id']} {ld.get('area_slug')} {ld.get('language_guess')}: phone fetched "
                  "only at dial time")
        if dry_run:
            return 0
        if settings.transport in ("simulator", "webrtc_mic"):
            print("No telephony transport configured (CALLER_TRANSPORT). Real owners need M5 (Exotel/Plivo + DLT). "
                  "Stopping instead of pretending to dial.")
            return 4
        if not loop_every:
            return 0
        time.sleep(loop_every)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake-tenent", action="store_true", help="run everything against an in-process fake Tenent")
    ap.add_argument("--lang", choices=["te", "hi", "en"], default="te")
    ap.add_argument("--voice", action="store_true", help="with --fake-tenent: real TTS + Whisper on both sides")
    ap.add_argument("--dry-run", action="store_true", help="real Tenent: list who is due, do not call")
    ap.add_argument("--loop", type=int, metavar="SECONDS", help="real Tenent: repeat every N seconds")
    a = ap.parse_args()
    if a.fake_tenent:
        sys.exit(asyncio.run(fake_run(f"{a.lang}-IN", a.voice)))
    sys.exit(asyncio.run(real_run(a.dry_run, a.loop)))
