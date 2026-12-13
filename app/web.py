"""M4 browser mic console: talk to the caller yourself, ₹0, no phone line.

    .venv/bin/uvicorn app.web:app --port 8765        # then open http://localhost:8765

Pick refresh or onboarding and a language, press Start call, speak as the
owner. Your words come from Chrome's speech recognition (fastest) or Whisper
(Groq, the Mac GPU, or the CPU); the caller answers with edge-tts, streamed so it
starts talking at once. Every turn is logged to runtime/console/<date>/<call>.jsonl. At the end the 4-layer validator runs and the page shows exactly what
would be sent to Tenent. The console never writes to Tenent: it uses the demo
listing / lead from app/demo.py.
"""
from __future__ import annotations

import asyncio
import base64
import json
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app import demo
from app.config import Settings
from app.core import interrupts
from app.core.conversation import CallSession
from app.core.llm_router import LLMRouter
from app.core.onboarding import OnboardingContext, OnboardingSession
from app.core.stt_router import STTError, STTRouter
from app.core.tts_router import TTSError, TTSRouter
from app.core.validator import Validator
from app.integrations.fake_tenent import AMENITIES
from app.runner.refresh import _payload, context_from_item

STATIC = Path(__file__).parent / "static"
LOGS = Path(__file__).resolve().parents[1] / "runtime" / "console"
SESSION_TTL = 3600

settings = Settings.load()
app = FastAPI(title="automation_caller console")
_sessions: dict[str, dict] = {}
_llm: LLMRouter | None = None
_stt: STTRouter | None = None
_tts = TTSRouter()
_speech: dict[str, tuple[str, str, float]] = {}  # id -> (text, language, created): played via /api/speech/<id>


def llm() -> LLMRouter:
    global _llm
    if _llm is None:
        _llm = LLMRouter.from_settings(settings)
    return _llm


def stt() -> STTRouter:
    global _stt
    if _stt is None:
        _stt = STTRouter(settings)
    return _stt


class NewSession(BaseModel):
    flow: str = "refresh"  # refresh | onboarding
    language: str = "te-IN"
    stream: bool = False   # True: return an audio_url that streams, instead of the whole MP3 in the JSON


async def _voice(text: str, language: str) -> str | None:
    try:
        return base64.b64encode((await _tts.synthesize(text, language=language, gender="female")).audio).decode()
    except TTSError:
        return None


async def _voice_fields(text: str, language: str, stream: bool) -> dict:
    if not stream:
        return {"audio": await _voice(text, language)}
    now = time.time()
    for k in [k for k, v in _speech.items() if now - v[2] > 600]:
        _speech.pop(k, None)
    key = uuid.uuid4().hex
    _speech[key] = (text, language, now)
    return {"audio": None, "audio_url": f"/api/speech/{key}"}


def _log(sid: str, entry: dict, record: dict) -> None:
    """One line per turn, so a bad call can be looked at afterwards (what was heard, how long each part took)."""
    try:
        day = time.strftime("%Y%m%d", time.localtime(entry["created"]))
        path = LOGS / day / f"{time.strftime('%H%M%S', time.localtime(entry['created']))}_{entry['flow']}_{sid[:8]}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps({"t": round(time.time() - entry["created"], 2), **record}, ensure_ascii=False) + "\n")
    except OSError:
        pass


@app.on_event("startup")
async def _warm_up():
    """Load Whisper and the LLM in the background now, not on the owner's first answer."""
    def run():
        try:
            stt().warm_up()
        except Exception:  # noqa: BLE001 - warm-up is best effort
            pass
    threading.Thread(target=run, daemon=True).start()

    async def ping():
        try:
            await llm().chat_json([{"role": "user", "content": 'Reply {"ok": true}'}], max_tokens=10)
        except Exception:  # noqa: BLE001
            pass
    asyncio.create_task(ping())


def _likely_lines(session, flow: str) -> list[str]:
    """What this call will probably say: its fixed templates filled with what we already know."""
    fields = {"owner": getattr(session.ctx, "owner_name", ""), "hostel": getattr(session.ctx, "hostel_name", ""),
              "pg": getattr(session.ctx, "pg_name", "")}
    if flow == "refresh":
        fields["rooms"] = session._rooms([v.id for v in session.ctx.variants])
    lines = []
    for tmpl in list(session.t.values()) + list(interrupts.REPLIES[session.ctx.language].values()):
        if isinstance(tmpl, str):
            try:
                lines.append(tmpl.format(**fields))
            except (KeyError, IndexError):
                pass
    return lines


@app.get("/api/speech/{key}")
async def speech(key: str):
    item = _speech.get(key)
    if not item:
        raise HTTPException(404, "no such line")
    text, language, _ = item

    async def gen():
        try:
            async for chunk in _tts.stream(text, language=language, gender="female"):
                yield chunk
        except TTSError:
            return
    return StreamingResponse(gen(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/")
def index():
    return FileResponse(STATIC / "console.html")


@app.get("/api/health")
def health():
    return {"llm": [f"{p.name}/{p.model}" for p in llm().providers], "stt": stt().providers,
            "local_whisper_model": settings.local_whisper_model, "mlx_whisper_model": settings.mlx_whisper_model}


@app.post("/api/sessions")
async def new_session(body: NewSession):
    if body.language not in ("te-IN", "hi-IN", "en-IN") or body.flow not in ("refresh", "onboarding"):
        raise HTTPException(400, "flow must be refresh|onboarding, language te-IN|hi-IN|en-IN")
    for sid in [s for s, v in _sessions.items() if time.time() - v["created"] > SESSION_TTL]:
        _sessions.pop(sid, None)
    if body.flow == "refresh":
        item = demo.demo_listing(body.language)
        session = CallSession(context_from_item(item), llm())
        about = {"hostel": item["title"], "rooms": [(v["label"], v["stock_count"], v["total_beds"]) for v in item["variants"]]}
    else:
        ctx = OnboardingContext(lead_id="demo-lead-1", language=body.language, pg_name=demo.DEMO_PG_NAME[body.language],
                                amenities=[(a["key"], a["label"]) for a in AMENITIES])
        session = OnboardingSession(ctx, llm())
        about = {"pg": ctx.pg_name, "lead": "demo-lead-1"}
    sid = uuid.uuid4().hex
    _sessions[sid] = {"session": session, "flow": body.flow, "language": body.language, "created": time.time()}
    text = session.opening()
    _log(sid, _sessions[sid], {"caller": text, "language": body.language})
    _sessions[sid]["prewarm"] = asyncio.create_task(_tts.prewarm(_likely_lines(session, body.flow), body.language))
    return {"id": sid, "about": about, "caller_text": text, **await _voice_fields(text, body.language, body.stream)}


@app.post("/api/sessions/{sid}/turn")
async def turn(sid: str, audio: UploadFile | None = File(None), text: str | None = Form(None),
               heard_by: str | None = Form(None), stream: bool = Form(False)):
    """text: typed, or already recognised in the browser (heard_by="chrome"). audio: recognised here."""
    entry = _sessions.get(sid)
    if not entry:
        raise HTTPException(404, "session expired; start a new call")
    session = entry["session"]
    lang = session.ctx.language  # the owner may have asked to switch language mid-call
    if session.done:
        raise HTTPException(409, "call already finished")
    stt_info = None
    if audio is not None:
        data = await audio.read()
        if not data:
            raise HTTPException(400, "empty recording")
        try:
            last_q = next((t["text"] for t in reversed(session.outcome.transcript) if t["role"] == "caller"), None)
            res = await stt().transcribe(data, audio.filename or "owner.webm", language=lang, prompt=last_q)
        except STTError as exc:
            raise HTTPException(502, f"speech-to-text failed: {exc}")
        heard = res.text.strip()
        stt_info = {"provider": res.provider, "model": res.model, "ms": res.latency_ms}
    elif text:
        heard = text.strip()
        if heard_by:
            stt_info = {"provider": heard_by, "model": "Chrome speech recognition", "ms": 0}
    else:
        raise HTTPException(400, "send audio or text")
    if not heard:
        heard = "..."
    t0 = time.perf_counter()
    caller_text = await session.handle(heard)
    think_ms = round((time.perf_counter() - t0) * 1000)
    lang = session.ctx.language
    owner_turn = next((t for t in reversed(session.outcome.transcript) if t["role"] == "owner"), {})
    out = {"heard": heard, "language": lang, "stt": stt_info, "think_ms": think_ms, "caller_text": caller_text,
           **await _voice_fields(caller_text, lang, stream),
           "done": session.done, "state": getattr(session, "step", getattr(session, "state", None)).value}
    _log(sid, entry, {"heard": heard, "stt": stt_info, "understood": owner_turn.get("interrupt") or owner_turn.get("understood"),
                      "think_ms": think_ms, "caller": caller_text, "state": out["state"]})
    if session.done:  # the 4-layer check can take seconds (LLM): say goodbye now, check afterwards
        _start_result(sid, entry)
        out["result_url"] = f"/api/sessions/{sid}/result"
    return out


def _start_result(sid: str, entry: dict) -> None:
    if "result" not in entry:
        async def run():
            r = await _result(entry)
            _log(sid, entry, {"result": {k: r.get(k) for k in ("status", "counts", "would_send")}})
            return r
        entry["result"] = asyncio.create_task(run())


@app.get("/api/sessions/{sid}/result")
async def result(sid: str):
    entry = _sessions.get(sid)
    if not entry or "result" not in entry:
        raise HTTPException(404, "no finished call with this id")
    return {"result": await entry["result"]}


@app.post("/api/sessions/{sid}/hangup")
async def hangup(sid: str):
    entry = _sessions.get(sid)
    if not entry:
        raise HTTPException(404, "session expired")
    if not entry["session"].done:
        entry["session"].hangup()
    _start_result(sid, entry)
    return {"done": True, "result": await entry["result"]}


async def _result(entry: dict) -> dict:
    session = entry["session"]
    validator = Validator(llm(), settings.default_max_beds_per_variant)
    o = session.outcome
    if entry["flow"] == "refresh":
        counts = o.counts if o.status == "confirmed" else dict(session.draft)
        report = await validator.validate_refresh(session.ctx, o) if counts else None
        would = ("POST /api/internal/caller/stock" if report and report.passed else
                 "review row + POST /api/internal/caller/review" if counts else "nothing (no confirmed numbers)")
        return {"status": o.status, "counts": counts, "proposed": _payload(session.ctx, counts),
                "validation": report.to_json() if report else None, "would_send": would, "notes": o.notes,
                "llm_calls": o.llm_calls}
    report = None
    if o.status == "completed":
        report = await validator.validate_onboarding(session.data, o)
    would = ("POST /api/internal/caller/onboard" if o.status == "completed" and session.data.consent.get("listing")
             else "POST /api/internal/caller/opt-out" if o.status == "opted_out"
             else f"POST /api/internal/caller/lead-status ({o.status})")
    return {"status": o.status, "data": session.result(), "validation": report.to_json() if report else None,
            "would_send": would, "notes": o.notes, "llm_calls": o.llm_calls, "consent": asdict(session.data)["consent"]}
