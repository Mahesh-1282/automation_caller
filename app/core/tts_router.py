"""Text-to-speech via edge-tts: free Microsoft neural voices, no API key.

Returns MP3 bytes. Telephony adapters (M5) convert to 8 kHz mu-law as needed.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import edge_tts

VOICES: dict[str, dict[str, str]] = {
    "te-IN": {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural"},
    "en-IN": {"male": "en-IN-PrabhatNeural", "female": "en-IN-NeerjaNeural"},
    "hi-IN": {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"},
}


@dataclass
class TTSResult:
    audio: bytes
    voice: str
    provider: str
    latency_ms: int
    mime: str = "audio/mpeg"


class TTSError(RuntimeError):
    pass


def pick_voice(language: str = "te-IN", gender: str = "female") -> str:
    by_gender = VOICES.get(language) or VOICES["en-IN"]
    return by_gender.get(gender, next(iter(by_gender.values())))


class TTSRouter:
    async def synthesize(self, text: str, language: str = "te-IN", gender: str = "female",
                         voice: str | None = None, rate: str = "+0%") -> TTSResult:
        voice = voice or pick_voice(language, gender)
        started = time.perf_counter()
        buf = bytearray()
        for attempt in range(3):  # the free service sometimes drops the connection mid-stream
            buf = bytearray()
            try:
                async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
                    if chunk["type"] == "audio":
                        buf.extend(chunk["data"])
                break
            except Exception as exc:
                if attempt == 2:
                    raise TTSError(f"edge-tts failed for {voice}: {exc}") from exc
                await asyncio.sleep(0.5 * (attempt + 1))
        if not buf:
            raise TTSError(f"edge-tts returned no audio for {voice}")
        return TTSResult(bytes(buf), voice, "edge-tts", int((time.perf_counter() - started) * 1000))
