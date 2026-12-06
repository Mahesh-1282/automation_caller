"""Self-test: a scripted "owner" talks to the caller, with real voice on both sides.

    python scripts/self_test_call.py                 # te, hi, en with audio
    python scripts/self_test_call.py --lang te
    python scripts/self_test_call.py --text          # skip audio (text only)

Each turn:
  caller text --edge-tts--> caller.mp3
  owner line  --edge-tts--> owner.mp3 --Whisper STT--> transcript --> CallSession
so the speech recognition the real call depends on is exercised too.

Output per language in runtime/self_test/<lang>/: every turn's mp3, call.mp3 (the
whole call stitched together, to listen to) and transcript.json.
Nothing is written to Supabase; the hostel below is a demo fixture.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RUNTIME_DIR, Settings  # noqa: E402
from app.core.conversation import CallContext, CallSession, Variant  # noqa: E402
from app.core.llm_router import LLMRouter  # noqa: E402
from app.core.stt_router import STTRouter  # noqa: E402
from app.core.tts_router import TTSRouter  # noqa: E402

VARIANTS = [
    Variant("v1", "2 Sharing AC", stock_count=3, total_beds=10),
    Variant("v2", "3 Sharing Non-AC", stock_count=1, total_beds=12),
]

# Owner replies are queued per caller state; the next one for the current state is used.
PERSONAS = {
    "te-IN": {
        "title": "Telugu owner, clean path ('full' = 0)",
        "owner": "రమేష్", "hostel": "శ్రీ సాయి బాయ్స్ హాస్టల్",
        "replies": {
            "GREET": ["అవును చెప్పండి"],
            "COLLECT": ["టూ షేరింగ్ లో రెండు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది"],
            "READBACK": ["అవును కరెక్ట్"],
        },
        "expect": {"status": "confirmed", "counts": {"v1": 2, "v2": 0}},
    },
    "hi-IN": {
        "title": "Hindi owner corrects a number during read-back",
        "owner": "सुरेश", "hostel": "श्री साई बॉयज़ हॉस्टल",
        "replies": {
            "GREET": ["हाँ बोलिए"],
            "COLLECT": ["दो शेयरिंग में एक बेड खाली है, तीन शेयरिंग में तीन बेड खाली हैं"],
            "READBACK": ["नहीं नहीं, तीन शेयरिंग में दो बेड खाली हैं", "हाँ, अब सही है"],
        },
        "expect": {"status": "confirmed", "counts": {"v1": 1, "v2": 2}},
    },
    "en-IN": {
        "title": "English owner answers one room at a time",
        "owner": "Mr. Rao", "hostel": "Sri Sai Boys Hostel",
        "replies": {
            "GREET": ["Yes, go ahead"],
            "COLLECT": ["Two sharing has four beds free", "Three sharing is full"],
            "READBACK": ["Yes, that's correct"],
        },
        "expect": {"status": "confirmed", "counts": {"v1": 4, "v2": 0}},
    },
}


async def run_call(lang: str, persona: dict, llm: LLMRouter, stt: STTRouter | None, tts: TTSRouter,
                   out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ctx = CallContext("demo-listing", persona["hostel"], persona["owner"], lang, VARIANTS)
    session = CallSession(ctx, llm)
    queues = {k: list(v) for k, v in persona["replies"].items()}
    audio_parts: list[bytes] = []
    stt_log = []

    async def speak(text: str, who: str, turn: int) -> bytes:
        res = await tts.synthesize(text, language=lang, gender="female" if who == "caller" else "male")
        (out_dir / f"{turn:02d}_{who}.mp3").write_bytes(res.audio)
        audio_parts.append(res.audio)
        return res.audio

    print(f"\n━━ {lang}: {persona['title']}")
    caller_text = session.opening()
    turn = 0
    while True:
        turn += 1
        print(f"  🤖 caller: {caller_text}")
        if tts:
            await speak(caller_text, "caller", turn)
        if session.done:
            break
        state = session.state.value
        if not queues.get(state):
            print(f"  ⚠️  persona has no reply for state {state}; ending")
            break
        line = queues[state].pop(0)
        heard = line
        if tts:
            audio = await speak(line, "owner", turn)
            if stt:
                res = await stt.transcribe(audio, f"{turn:02d}_owner.mp3", language=lang)
                heard = res.text
                stt_log.append({"said": line, "heard": heard, "model": res.model, "ms": res.latency_ms})
        print(f"  👤 owner : {line}")
        if heard != line:
            print(f"     STT heard: {heard}")
        caller_text = await session.handle(heard)
        understood = session.outcome.transcript[-2].get("understood") if len(session.outcome.transcript) > 1 else None
        if understood:
            print(f"     → understood: {understood}")

    o = session.outcome
    expect = persona["expect"]
    ok = o.status == expect["status"] and o.counts == expect["counts"] and o.readback_confirmed
    if audio_parts:
        (out_dir / "call.mp3").write_bytes(b"".join(audio_parts))
    result = {
        "language": lang, "persona": persona["title"], "pass": ok,
        "expected": expect, "got": {"status": o.status, "counts": o.counts, "readback_confirmed": o.readback_confirmed},
        "transcript": o.transcript, "stt": stt_log, "llm_calls": o.llm_calls, "notes": o.notes,
    }
    (out_dir / "transcript.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    verdict = "✅ PASS" if ok else "❌ FAIL"
    print(f"  {verdict}  status={o.status} counts={o.counts} (expected {expect['counts']})")
    if audio_parts:
        print(f"  🎧 {out_dir / 'call.mp3'}")
    return result


async def main(langs: list[str], text_only: bool, stt_model: str | None) -> int:
    settings = Settings.load()
    if stt_model:
        settings.local_whisper_model = stt_model
    llm = LLMRouter.from_settings(settings)
    print("LLM chain:", " → ".join(f"{p.name}/{p.model}" for p in llm.providers))
    tts = None if text_only else TTSRouter()
    stt = None
    if not text_only:
        stt = STTRouter(settings)
        if not stt.providers:
            print("No STT provider (set GROQ_API_KEY or pip install faster-whisper); owner audio won't be transcribed")
            stt = None
        else:
            print("STT chain:", stt.providers, f"(local model: {settings.local_whisper_model})")

    started = time.time()
    results = []
    for lang in langs:
        results.append(await run_call(lang, PERSONAS[lang], llm, stt, tts, RUNTIME_DIR / "self_test" / lang))
    passed = sum(r["pass"] for r in results)
    print(f"\n{passed}/{len(results)} calls passed ({time.time() - started:.0f}s)")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", nargs="+", choices=["te", "hi", "en"], default=["te", "hi", "en"])
    ap.add_argument("--text", action="store_true", help="text only: no TTS/STT")
    ap.add_argument("--stt-model", help="local Whisper size, e.g. small, medium, large-v3-turbo")
    a = ap.parse_args()
    sys.exit(asyncio.run(main([f"{l}-IN" for l in a.lang], a.text, a.stt_model)))
