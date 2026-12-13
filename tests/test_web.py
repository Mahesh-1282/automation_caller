"""M4 console API: a full typed call through the HTTP endpoints (TTS stubbed, fake LLM)."""
import json

from fastapi.testclient import TestClient

from app import demo, web
from app.core.tts_router import TTSResult, sentences
from tests.fakes import FakeLLM


class QuietTTS:
    async def synthesize(self, text, **kw):
        return TTSResult(audio=b"ID3", voice="test", provider="test", latency_ms=1)

    async def stream(self, text, **kw):
        for part in sentences(text):
            yield part.encode()

    async def prewarm(self, lines, language, **kw):
        return 0


def client(monkeypatch, tmp_path):
    monkeypatch.setattr(web, "_llm", FakeLLM())
    monkeypatch.setattr(web, "_tts", QuietTTS())
    monkeypatch.setattr(web, "LOGS", tmp_path)
    return TestClient(web.app)


def finished(c, last):
    """The goodbye comes at once; the 4-layer check result is fetched afterwards."""
    assert last["done"] and "result" not in last
    return c.get(last["result_url"]).json()["result"]


def test_console_page_and_refresh_call(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    assert "Talk to the Tenent caller" in c.get("/").text
    s = c.post("/api/sessions", json={"flow": "refresh", "language": "en-IN"}).json()
    assert "automated call" in s["caller_text"] and s["audio"]
    last = None
    for line in demo.REFRESH_OWNER["en-IN"]:
        last = c.post(f"/api/sessions/{s['id']}/turn", data={"text": line}).json()
    result = finished(c, last)
    assert result["status"] == "confirmed" and result["counts"] == {"v1": 4, "v2": 0}
    assert result["would_send"] == "POST /api/internal/caller/stock"
    # every turn is logged, with what was heard and how long the caller took to think
    log = [json.loads(x) for f in tmp_path.rglob("*.jsonl") for x in f.read_text().splitlines()]
    assert any(x.get("heard") == "Yes, go ahead" and "think_ms" in x for x in log)
    assert any(x.get("result", {}).get("status") == "confirmed" for x in log)


def test_console_onboarding_call(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    s = c.post("/api/sessions", json={"flow": "onboarding", "language": "hi-IN"}).json()
    for line in demo.ONBOARDING_OWNER["hi-IN"]:
        last = c.post(f"/api/sessions/{s['id']}/turn", data={"text": line}).json()
    result = finished(c, last)
    assert result["status"] == "completed" and result["validation"]["passed"]
    assert result["would_send"] == "POST /api/internal/caller/onboard"


def test_streamed_voice_and_chrome_words(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    s = c.post("/api/sessions", json={"flow": "refresh", "language": "te-IN", "stream": True}).json()
    assert s["audio"] is None and s["audio_url"].startswith("/api/speech/")
    audio = c.get(s["audio_url"])
    assert audio.headers["content-type"] == "audio/mpeg" and "ఆటోమేటెడ్".encode() in audio.content
    t = c.post(f"/api/sessions/{s['id']}/turn", data={"text": "అవును చెప్పండి", "heard_by": "chrome", "stream": "true"}).json()
    assert t["stt"]["provider"] == "chrome" and t["audio_url"] and t["think_ms"] >= 0


def test_console_rejects_bad_input(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    assert c.post("/api/sessions", json={"flow": "x", "language": "en-IN"}).status_code == 400
    assert c.post("/api/sessions/nope/turn", data={"text": "hi"}).status_code == 404
