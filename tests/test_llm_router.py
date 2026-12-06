"""Offline tests for the LLM router (mocked HTTP — no keys or network needed)."""
import asyncio
import json

import httpx
import pytest

from app.config import Settings
from app.core.llm_router import LLMError, LLMProvider, LLMRouter, build_providers, parse_json_reply


def reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def make_router(handler, names=("nvidia", "groq", "ollama")) -> LLMRouter:
    providers = [LLMProvider(n, f"https://{n}.test/v1", f"{n}-model", "k") for n in names]
    return LLMRouter(providers, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def test_parse_json_reply_handles_fences_and_chatter():
    assert parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_reply('Sure! Here it is: {"counts": {"x": 2}} hope that helps') == {"counts": {"x": 2}}
    with pytest.raises(ValueError):
        parse_json_reply("no json here")


def test_falls_back_on_rate_limit_then_succeeds():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.host == "nvidia.test":
            return httpx.Response(429, text="rate limited")
        return reply("hello")

    result = asyncio.run(make_router(handler).chat([{"role": "user", "content": "hi"}]))
    assert result.provider == "groq"
    assert result.fallbacks == ["nvidia/nvidia-model"]
    assert seen == ["nvidia.test", "groq.test"]


def test_chat_json_skips_provider_with_invalid_json():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "nvidia.test":
            return reply("I think there are two beds")  # not JSON
        return reply('{"counts": {"2 Sharing": 2}}')

    parsed, result = asyncio.run(make_router(handler).chat_json([{"role": "user", "content": "x"}]))
    assert parsed == {"counts": {"2 Sharing": 2}}
    assert result.provider == "groq"


def test_json_mode_only_sent_to_supporting_providers():
    bodies = {}

    def handler(request: httpx.Request) -> httpx.Response:
        bodies[request.url.host] = json.loads(request.content)
        return httpx.Response(500) if request.url.host == "nvidia.test" else reply('{"ok": true}')

    asyncio.run(make_router(handler).chat_json([{"role": "user", "content": "x"}]))
    assert "response_format" not in bodies["nvidia.test"]
    assert bodies["groq.test"]["response_format"] == {"type": "json_object"}


def test_all_providers_failing_raises_with_every_attempt():
    router = make_router(lambda r: httpx.Response(503, text="down"))
    with pytest.raises(LLMError) as err:
        asyncio.run(router.chat([{"role": "user", "content": "x"}]))
    assert len(err.value.attempts) == 3


def test_build_providers_skips_missing_keys_and_prefers_verified():
    s = Settings(groq_api_key="g", llm_provider_order=["nvidia", "groq", "ollama"])
    active = {"llm": {"groq": {"ok": False}, "ollama": {"ok": True, "model": "qwen2.5:7b"}}}
    providers = build_providers(s, active)
    assert [p.name for p in providers] == ["ollama", "groq"]  # no nvidia key; verified first
    assert providers[0].model == "qwen2.5:7b"
    assert providers[0].base_url == "http://localhost:11434/v1"


def test_model_override_wins():
    s = Settings(nvidia_api_key="n", llm_provider_order=["nvidia"], model_overrides={"nvidia": "x/y"})
    assert build_providers(s, {"llm": {"nvidia": {"ok": True, "model": "a/b"}}})[0].model == "x/y"
