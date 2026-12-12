"""M4 browser mic console: talk to the caller yourself, ₹0, no phone line.

    .venv/bin/uvicorn app.web:app --port 8765        # then open http://localhost:8765

Pick refresh or onboarding and a language, press the mic button, speak as the
owner. Your audio goes to Whisper (Groq or local), the caller answers with
edge-tts. At the end the 4-layer validator runs and the page shows exactly what
would be sent to Tenent. The console never writes to Tenent: it uses the demo
listing / lead from app/demo.py.
"""
from __future__ import annotations

import base64
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import demo
from app.config import Settings
from app.core.conversation import CallSession
from app.core.llm_router import LLMRouter
from app.core.onboarding import OnboardingContext, OnboardingSession
from app.core.stt_router import STTError, STTRouter
from app.core.tts_router import TTSError, TTSRouter
from app.core.validator import Validator
from app.integrations.fake_tenent import AMENITIES
from app.runner.refresh import _payload, context_from_item

STATIC = Path(__file__).parent / "static"
SESSION_TTL = 3600

settings = Settings.load()
app = FastAPI(title="automation_caller console")
_sessions: dict[str, dict] = {}
_llm: LLMRouter | None = None
_stt: STTRouter | None = None
_tts = TTSRouter()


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


async def _voice(text: str, language: str) -> str | None:
    try:
        return base64.b64encode((await _tts.synthesize(text, language=language, gender="female")).audio).decode()
    except TTSError:
        return None


@app.get("/")
def index():
    return FileResponse(STATIC / "console.html")


@app.get("/api/health")
def health():
    return {"llm": [f"{p.name}/{p.model}" for p in llm().providers], "stt": stt().providers,
            "local_whisper_model": settings.local_whisper_model}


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
    return {"id": sid, "about": about, "caller_text": text, "audio": await _voice(text, body.language)}


@app.post("/api/sessions/{sid}/turn")
async def turn(sid: str, audio: UploadFile | None = File(None), text: str | None = Form(None)):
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
    else:
        raise HTTPException(400, "send audio or text")
    if not heard:
        heard = "..."
    caller_text = await session.handle(heard)
    lang = session.ctx.language
    out = {"heard": heard, "language": lang, "stt": stt_info, "caller_text": caller_text, "audio": await _voice(caller_text, lang),
           "done": session.done, "state": getattr(session, "step", getattr(session, "state", None)).value}
    if session.done:
        out["result"] = await _result(entry)
    return out


@app.post("/api/sessions/{sid}/hangup")
async def hangup(sid: str):
    entry = _sessions.get(sid)
    if not entry:
        raise HTTPException(404, "session expired")
    entry["session"].hangup()
    return {"done": True, "result": await _result(entry)}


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
