"""Speech-to-text router.

Order (STT_PROVIDER_ORDER): Groq Whisper (free tier, strong on Telugu/Hindi/
Indian English) -> local faster-whisper (offline, CPU; only if installed).
"""
from __future__ import annotations

import asyncio
import io
import time
from dataclasses import dataclass

import httpx

from app.config import Settings

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

# "te-IN" -> "te" (Whisper uses ISO-639-1)
def _lang_code(language: str | None) -> str | None:
    return language.split("-")[0].lower() if language else None


@dataclass
class STTResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    language: str | None = None


class STTError(RuntimeError):
    pass


def decode_audio_16k(audio: bytes):
    """Decode any audio (mp3/wav/webm/ogg) to mono float32 16 kHz samples.

    We decode ourselves instead of letting faster-whisper do it: its decoder
    passes an argument (metadata_errors) that newer PyAV releases removed.
    """
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(io.BytesIO(audio), mode="r") as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def local_whisper_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


class STTRouter:
    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None):
        self.settings = settings or Settings.load()
        self._client = client
        self._local_model = None

    @property
    def providers(self) -> list[str]:
        out = []
        for name in self.settings.stt_provider_order:
            if name == "groq" and self.settings.groq_api_key:
                out.append(name)
            elif name == "local" and local_whisper_available():
                out.append(name)
        return out

    async def _groq(self, audio: bytes, filename: str, language: str | None) -> STTResult:
        started = time.perf_counter()
        data = {"model": self.settings.groq_stt_model, "response_format": "json", "temperature": "0"}
        if language:
            data["language"] = language
        client = self._client or httpx.AsyncClient()
        try:
            resp = await client.post(
                GROQ_STT_URL,
                headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
                data=data,
                files={"file": (filename, audio)},
                timeout=60,
            )
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code >= 400:
            raise STTError(f"groq HTTP {resp.status_code}: {resp.text[:160]}")
        return STTResult(resp.json().get("text", "").strip(), "groq", self.settings.groq_stt_model,
                         int((time.perf_counter() - started) * 1000), language)

    async def _local(self, audio: bytes, language: str | None) -> STTResult:
        from faster_whisper import WhisperModel

        started = time.perf_counter()
        if self._local_model is None:
            self._local_model = await asyncio.to_thread(
                WhisperModel, self.settings.local_whisper_model, device="cpu", compute_type="int8")

        def run() -> str:
            segments, _ = self._local_model.transcribe(decode_audio_16k(audio), language=language, beam_size=5)
            return " ".join(s.text for s in segments).strip()

        text = await asyncio.to_thread(run)
        return STTResult(text, "local", f"faster-whisper/{self.settings.local_whisper_model}",
                         int((time.perf_counter() - started) * 1000), language)

    async def transcribe(self, audio: bytes, filename: str = "audio.mp3", language: str | None = None) -> STTResult:
        """language: BCP-47 like 'te-IN' or None to auto-detect."""
        code = _lang_code(language)
        errors = []
        for name in self.providers:
            try:
                if name == "groq":
                    return await self._groq(audio, filename, code)
                return await self._local(audio, code)
            except Exception as exc:  # try the next provider
                errors.append(f"{name}: {exc}")
        raise STTError("No STT provider worked: " + ("; ".join(errors) or
                       "none configured (set GROQ_API_KEY or `pip install faster-whisper`)"))
