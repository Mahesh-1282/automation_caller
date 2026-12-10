"""LLM router: one OpenAI-compatible chat API over several free providers.

Order (configurable): NVIDIA NIM -> Groq -> Gemini -> local Ollama.
A provider is skipped on a network error, HTTP error (401/429/5xx...), empty
reply, or — for chat_json — a reply that isn't valid JSON. The result says
which provider/model answered, so call logs can record it.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import httpx

from app.config import Settings, load_active_providers

PROVIDER_BASE_URLS = {
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}

# First choice when neither an override nor a preflight pick exists.
DEFAULT_MODELS = {
    "nvidia": "meta/llama-3.3-70b-instruct",
    "groq": "llama-3.3-70b-versatile",
    "gemini": "gemini-2.5-flash",
    "ollama": "qwen2.5:7b",
}

# NVIDIA's hosted models don't all accept response_format; we rely on the
# prompt + tolerant parsing there instead.
JSON_MODE_PROVIDERS = {"groq", "gemini", "ollama"}


class LLMError(RuntimeError):
    """Every configured provider failed."""

    def __init__(self, attempts: list[str]):
        super().__init__("All LLM providers failed: " + "; ".join(attempts))
        self.attempts = attempts


@dataclass
class LLMProvider:
    name: str
    base_url: str
    model: str
    api_key: str = ""
    timeout: float = 30.0

    @property
    def supports_json_mode(self) -> bool:
        return self.name in JSON_MODE_PROVIDERS


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    fallbacks: list[str] = field(default_factory=list)  # providers that failed first


def parse_json_reply(text: str) -> dict:
    """Parse a model's JSON reply, tolerating ```json fences and chatter around it."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"no JSON object in reply: {text[:120]!r}")
        value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("JSON reply is not an object")
    return value


def build_providers(settings: Settings, active: dict | None = None) -> list[LLMProvider]:
    """Providers in configured order, skipping ones without a key.

    Model choice: explicit *_MODEL env > preflight's verified pick > default.
    If preflight ran and marked a provider as not working, it goes last.
    """
    active = load_active_providers() if active is None else active
    picks = active.get("llm", {}) if active else {}
    keys = {"nvidia": settings.nvidia_api_key, "groq": settings.groq_api_key, "gemini": settings.gemini_api_key}

    providers: list[LLMProvider] = []
    for name in settings.llm_provider_order:
        if name == "ollama":
            base_url, key = f"{settings.ollama_base_url}/v1", ""
        elif name in PROVIDER_BASE_URLS:
            if not keys.get(name):
                continue
            base_url, key = PROVIDER_BASE_URLS[name], keys[name]
        else:
            continue
        model = settings.model_overrides.get(name) or picks.get(name, {}).get("model") or DEFAULT_MODELS[name]
        providers.append(LLMProvider(name=name, base_url=base_url, model=model, api_key=key,
                                     timeout=60.0 if name == "ollama" else 30.0))

    if picks:
        providers.sort(key=lambda p: 0 if picks.get(p.name, {}).get("ok") else 1)  # stable sort keeps order
    return providers


class LLMRouter:
    def __init__(self, providers: list[LLMProvider], client: httpx.AsyncClient | None = None):
        if not providers:
            raise ValueError("No LLM providers configured. Add a key to .env or start Ollama.")
        self.providers = providers
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> "LLMRouter":
        return cls(build_providers(settings or Settings.load()), client=client)

    async def _call(self, client: httpx.AsyncClient, p: LLMProvider, messages: list[dict], *,
                    json_mode: bool, temperature: float, max_tokens: int) -> str:
        body: dict = {"model": p.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if json_mode and p.supports_json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {p.api_key}"} if p.api_key else {}
        resp = await client.post(f"{p.base_url}/chat/completions", json=body, headers=headers, timeout=p.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:160]}")
        text = (resp.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
        if not text.strip():
            raise RuntimeError("empty reply")
        return text

    async def _run(self, messages: list[dict], *, json_mode: bool, temperature: float, max_tokens: int,
                   only: str | None = None, avoid: str | None = None) -> tuple[LLMResult, dict | None]:
        attempts: list[str] = []
        client = self._client or httpx.AsyncClient()
        # avoid: try other providers first (an "independent" second opinion), that one only as last resort
        order = sorted(self.providers, key=lambda p: p.name == avoid) if avoid else self.providers
        try:
            for p in order:
                if only and p.name != only:
                    continue
                started = time.perf_counter()
                try:
                    text = await self._call(client, p, messages, json_mode=json_mode,
                                            temperature=temperature, max_tokens=max_tokens)
                    parsed = parse_json_reply(text) if json_mode else None
                except (httpx.HTTPError, RuntimeError, ValueError, KeyError) as exc:
                    attempts.append(f"{p.name}/{p.model}: {exc}")
                    continue
                latency = int((time.perf_counter() - started) * 1000)
                return LLMResult(text, p.name, p.model, latency, fallbacks=[a.split(":")[0] for a in attempts]), parsed
        finally:
            if self._client is None:
                await client.aclose()
        raise LLMError(attempts or ["no provider matched"])

    async def chat(self, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 512,
                   only: str | None = None) -> LLMResult:
        result, _ = await self._run(messages, json_mode=False, temperature=temperature,
                                    max_tokens=max_tokens, only=only)
        return result

    async def chat_json(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 512,
                        only: str | None = None, avoid: str | None = None) -> tuple[dict, LLMResult]:
        result, parsed = await self._run(messages, json_mode=True, temperature=temperature,
                                         max_tokens=max_tokens, only=only, avoid=avoid)
        assert parsed is not None
        return parsed, result
