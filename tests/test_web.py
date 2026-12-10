"""M4 console API: a full typed call through the HTTP endpoints (TTS stubbed, fake LLM)."""
from fastapi.testclient import TestClient

from app import demo, web
from app.core.tts_router import TTSResult
from tests.fakes import FakeLLM


class QuietTTS:
    async def synthesize(self, text, **kw):
        return TTSResult(audio=b"ID3", voice="test", provider="test", latency_ms=1)


def client(monkeypatch):
    monkeypatch.setattr(web, "_llm", FakeLLM())
    monkeypatch.setattr(web, "_tts", QuietTTS())
    return TestClient(web.app)


def test_console_page_and_refresh_call(monkeypatch):
    c = client(monkeypatch)
    assert "Talk to the Tenent caller" in c.get("/").text
    s = c.post("/api/sessions", json={"flow": "refresh", "language": "en-IN"}).json()
    assert "automated call" in s["caller_text"] and s["audio"]
    last = None
    for line in demo.REFRESH_OWNER["en-IN"]:
        last = c.post(f"/api/sessions/{s['id']}/turn", data={"text": line}).json()
    assert last["done"] and last["result"]["status"] == "confirmed"
    assert last["result"]["counts"] == {"v1": 4, "v2": 0}
    assert last["result"]["would_send"] == "POST /api/internal/caller/stock"


def test_console_onboarding_call(monkeypatch):
    c = client(monkeypatch)
    s = c.post("/api/sessions", json={"flow": "onboarding", "language": "hi-IN"}).json()
    for line in demo.ONBOARDING_OWNER["hi-IN"]:
        last = c.post(f"/api/sessions/{s['id']}/turn", data={"text": line}).json()
    assert last["done"] and last["result"]["status"] == "completed"
    assert last["result"]["validation"]["passed"]
    assert last["result"]["would_send"] == "POST /api/internal/caller/onboard"


def test_console_rejects_bad_input(monkeypatch):
    c = client(monkeypatch)
    assert c.post("/api/sessions", json={"flow": "x", "language": "en-IN"}).status_code == 400
    assert c.post("/api/sessions/nope/turn", data={"text": "hi"}).status_code == 404
