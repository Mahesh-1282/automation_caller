"""Text-to-speech via edge-tts: free Microsoft neural voices, no API key.

Returns MP3 bytes. Telephony adapters (M5) convert to 8 kHz mu-law as needed.

Speed: edge-tts needs ~0.7-1 s before the first audio of a sentence. The caller only says
fixed lines (questions, "Sorry, I didn't catch that", ...) plus some numbers, so audio is
cached per sentence, in memory and on disk (runtime/tts_cache): a repeated sentence plays at
once, even inside a new combination ("Sorry, I didn't catch that. <question>"). `stream()`
plays sentence by sentence, making the uncached ones in parallel, and `prewarm()` makes a
call's questions while the call is ringing.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from pathlib import Path

import edge_tts

VOICES: dict[str, dict[str, str]] = {
    "te-IN": {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural"},
    "en-IN": {"male": "en-IN-PrabhatNeural", "female": "en-IN-NeerjaNeural"},
    "hi-IN": {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"},
}
CACHE_DIR = Path(__file__).resolve().parents[2] / "runtime" / "tts_cache"

# sentence ends, but not "Mr. Rao" / "Dr. Rao"
_SENTENCE_END = re.compile(r"(?<=[.!?।])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)\s+")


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


def sentences(text: str) -> list[str]:
    """Split into sentences; very short pieces ride along with the next one ("Sure." + question)."""
    parts = [p.strip() for p in _SENTENCE_END.split(text.strip()) if p.strip()]
    out: list[str] = []
    carry = ""
    for i, p in enumerate(parts):
        p = f"{carry} {p}".strip() if carry else p
        if len(p) < 12 and i < len(parts) - 1:
            carry = p
            continue
        carry = ""
        out.append(p)
    if carry:
        out.append(carry)
    return out or [text]


class TTSRouter:
    MEMORY_ITEMS = 600

    def __init__(self, cache_dir: Path | None = CACHE_DIR):
        self._mem: OrderedDict[str, bytes] = OrderedDict()
        self._dir = cache_dir
        self._pending: dict[str, asyncio.Task] = {}  # sentences being made right now (no double work)

    # ---------------------------------------------------------------- cache
    @staticmethod
    def _key(text: str, voice: str, rate: str) -> str:
        return hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()

    def cached(self, text: str, voice: str, rate: str = "+0%") -> bytes | None:
        key = self._key(text, voice, rate)
        if key in self._mem:
            self._mem.move_to_end(key)
            return self._mem[key]
        if self._dir:
            f = self._dir / f"{key}.mp3"
            if f.exists():
                data = f.read_bytes()
                self._remember_key(key, data, write=False)
                return data
        return None

    def _remember_key(self, key: str, audio: bytes, write: bool = True) -> None:
        self._mem[key] = audio
        while len(self._mem) > self.MEMORY_ITEMS:
            self._mem.popitem(last=False)
        if write and self._dir:
            try:
                self._dir.mkdir(parents=True, exist_ok=True)
                (self._dir / f"{key}.mp3").write_bytes(audio)
            except OSError:
                pass

    # ---------------------------------------------------------------- making audio
    async def _make(self, text: str, voice: str, rate: str) -> bytes:
        """One sentence, whole, cached. Concurrent requests for the same sentence share the work."""
        hit = self.cached(text, voice, rate)
        if hit:
            return hit
        key = self._key(text, voice, rate)
        if key not in self._pending:
            self._pending[key] = asyncio.ensure_future(self._fetch(text, voice, rate))
        try:
            audio = await asyncio.shield(self._pending[key])
        finally:
            task = self._pending.get(key)
            if task is not None and task.done():
                self._pending.pop(key, None)
        return audio

    async def _fetch(self, text: str, voice: str, rate: str) -> bytes:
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
        self._remember_key(self._key(text, voice, rate), bytes(buf))
        return bytes(buf)

    async def _stream_one(self, text: str, voice: str, rate: str) -> AsyncIterator[bytes]:
        """First uncached sentence: hand out audio chunks as they arrive (playback starts sooner)."""
        key = self._key(text, voice, rate)
        if key in self._pending:  # someone is already making it (prewarm): just wait for it
            yield await self._make(text, voice, rate)
            return
        buf = bytearray()
        try:
            async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
                if chunk["type"] == "audio":
                    buf.extend(chunk["data"])
                    yield chunk["data"]
        except Exception:
            if not buf:
                yield await self._make(text, voice, rate)
            return
        if buf:
            self._remember_key(key, bytes(buf))

    async def stream(self, text: str, language: str = "te-IN", gender: str = "female",
                     rate: str = "+0%") -> AsyncIterator[bytes]:
        """MP3 for the whole line, sentence by sentence. Cached sentences come at once; the first
        missing one streams while the later missing ones are made in parallel."""
        voice = pick_voice(language, gender)
        parts = sentences(text)
        first_missing = next((i for i, p in enumerate(parts) if self.cached(p, voice, rate) is None), None)
        later = {i: asyncio.ensure_future(self._make(p, voice, rate)) for i, p in enumerate(parts)
                 if first_missing is not None and i > first_missing and self.cached(p, voice, rate) is None}
        try:
            for i, p in enumerate(parts):
                hit = self.cached(p, voice, rate)
                if hit:
                    yield hit
                elif i in later:
                    yield await later[i]
                else:
                    async for chunk in self._stream_one(p, voice, rate):
                        yield chunk
        finally:
            for t in later.values():
                if not t.done():
                    t.cancel()

    async def synthesize(self, text: str, language: str = "te-IN", gender: str = "female",
                         voice: str | None = None, rate: str = "+0%") -> TTSResult:
        voice = voice or pick_voice(language, gender)
        started = time.perf_counter()
        parts = sentences(text)
        hits = [self.cached(p, voice, rate) for p in parts]
        audio = await asyncio.gather(*[self._make(p, voice, rate) for p in parts])
        provider = "edge-tts (cached)" if all(hits) else "edge-tts"
        return TTSResult(b"".join(audio), voice, provider, int((time.perf_counter() - started) * 1000))

    async def prewarm(self, lines: Iterable[str], language: str, gender: str = "female", rate: str = "+0%",
                      parallel: int = 3) -> int:
        """Make the sentences of lines the call will probably say, in the background. Returns how many were new."""
        voice = pick_voice(language, gender)
        todo = list(dict.fromkeys(p for line in lines for p in sentences(line)
                                  if self.cached(p, voice, rate) is None))
        gate = asyncio.Semaphore(parallel)

        async def one(p: str):
            async with gate:
                try:
                    await self._make(p, voice, rate)
                except TTSError:
                    pass
        await asyncio.gather(*[one(p) for p in todo])
        return len(todo)
