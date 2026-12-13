"""Speech-to-text router.

Order (STT_PROVIDER_ORDER): Groq Whisper (free tier, strong on Telugu/Hindi/
Indian English) -> mlx (Whisper on the Apple-silicon GPU, offline, ~1 s) ->
local faster-whisper (offline, CPU, 4-10 s; only if installed).
"""
from __future__ import annotations

import asyncio
import io
import platform
import threading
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


# Scripts a reply may legitimately contain, per language (Latin + digits always allowed).
_ALLOWED = {"te": r"\u0C00-\u0C7F", "hi": r"\u0900-\u097F", "en": ""}


_QUESTION_WORDS = ("how many", "how much", "what is", "ఎన్ని", "ఎంత", "ఏమిటి", "कितना", "कितने", "कितनी", "क्या है")


def echoes_prompt(text: str, prompt: str | None) -> bool:
    """On unclear audio Whisper sometimes 'hears' the question it was given as context.
    An echo repeats the question word ("कितना", "ఎన్ని", "how many") and most of the
    question's words; a real answer reuses room words but not the question word."""
    import difflib
    import re

    if not text or not prompt:
        return False
    low, plow = text.lower(), prompt.lower()
    if not any(q in low and q in plow for q in _QUESTION_WORDS):
        return False
    words = [w for w in re.findall(r"\w+", low) if len(w) > 1]
    pwords = re.findall(r"\w+", plow)
    hits = sum(1 for w in words if difflib.get_close_matches(w, pwords, n=1, cutoff=0.75))
    return bool(words) and hits / len(words) >= 0.5


def _too_long_for_audio(text: str, audio: bytes) -> bool:
    """Nobody says 25 words in one second: more than 5 words per second of audio is invented."""
    if len(text.split()) < 8:
        return False
    try:
        seconds = len(decode_audio_16k(audio)) / 16000
    except Exception:
        return False
    return seconds > 0 and len(text.split()) / seconds > 5


def looks_hallucinated(text: str, language: str | None) -> bool:
    """Whisper invents text on short or unclear audio: other scripts (Cyrillic, CJK ...)
    or a long run of nonsense. Such output must never be read as an owner's answer."""
    import re

    if not text:
        return False
    allowed = _ALLOWED.get(_lang_code(language) or "en", "")
    foreign = re.findall(rf"[^\sA-Za-z0-9{allowed}.,;:!?'\"()\-₹%/।]", text)
    if len(foreign) >= 2:
        return True
    if re.search(r"(.{1,8}?)\1{5,}", text):  # stuck in a loop: "దదదదదద", "హాలో కాలో కాలో కాలో ..."
        return True
    return len(text.split()) > 40  # an owner's turn on this call is never a speech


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


def mlx_available() -> bool:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return False
    try:
        import mlx_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def trim_silence(samples, rate: int = 16000):
    """Cut the quiet before and after speech (Whisper without a VAD invents text in silence).
    Returns None when there is no speech at all."""
    import numpy as np

    frame = rate // 50  # 20 ms
    n = len(samples) // frame
    if n == 0:
        return None
    rms = np.sqrt((samples[: n * frame].reshape(n, frame) ** 2).mean(axis=1))
    floor = float(np.percentile(rms, 20))
    voiced = np.where(rms > max(0.006, floor * 3))[0]
    if len(voiced) < 5:  # under 0.1 s of sound: nobody spoke
        return None
    pad = 10  # 200 ms
    start, end = max(0, voiced[0] - pad), min(n, voiced[-1] + pad + 1)
    return samples[start * frame: end * frame]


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
            elif name == "mlx" and mlx_available():
                out.append(name)
            elif name == "local" and local_whisper_available():
                out.append(name)
        return out

    _mlx_lock = threading.Lock()  # one GPU job at a time

    async def _mlx(self, audio: bytes, language: str | None, prompt: str | None = None) -> STTResult:
        import mlx_whisper

        started = time.perf_counter()
        repo = self.settings.mlx_whisper_model

        def run() -> str:
            samples = trim_silence(decode_audio_16k(audio))
            if samples is None:
                return ""
            with self._mlx_lock:
                # greedy first; if it loops ("హాలో కాలో కాలో ..."), Whisper's usual fallback retries warmer
                out = mlx_whisper.transcribe(samples, path_or_hf_repo=repo, language=language,
                                             temperature=(0.0, 0.2, 0.4, 0.6), compression_ratio_threshold=2.0,
                                             condition_on_previous_text=False,
                                             initial_prompt=prompt[-400:] if prompt else None)
            return out["text"].strip()

        text = await asyncio.to_thread(run)
        return STTResult(text, "mlx", f"mlx-whisper/{repo.split('/')[-1]} (Mac GPU)",
                         int((time.perf_counter() - started) * 1000), language)

    def warm_up(self) -> None:
        """Load the local model now, so the first answer of a call isn't slow (blocking; run in a thread)."""
        import numpy as np

        if "mlx" in self.providers:
            import mlx_whisper
            # the GPU compiles its kernels on first use per language: do it now, not on the owner's first answer
            noise = (np.random.default_rng(0).standard_normal(16000 * 2) * 0.05).astype(np.float32)
            for code in ("te", "hi", "en"):
                with self._mlx_lock:
                    mlx_whisper.transcribe(noise, path_or_hf_repo=self.settings.mlx_whisper_model, language=code,
                                           temperature=0.0, condition_on_previous_text=False)

    async def _groq(self, audio: bytes, filename: str, language: str | None, prompt: str | None = None) -> STTResult:
        started = time.perf_counter()
        data = {"model": self.settings.groq_stt_model, "response_format": "json", "temperature": "0"}
        if language:
            data["language"] = language
        if prompt:
            data["prompt"] = prompt[-400:]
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

    async def _local(self, audio: bytes, language: str | None, prompt: str | None = None) -> STTResult:
        from faster_whisper import WhisperModel

        started = time.perf_counter()
        if self._local_model is None:
            self._local_model = await asyncio.to_thread(
                WhisperModel, self.settings.local_whisper_model, device="cpu", compute_type="int8")

        def run() -> str:
            segments, _ = self._local_model.transcribe(decode_audio_16k(audio), language=language, beam_size=5,
                                                       initial_prompt=prompt[-400:] if prompt else None,
                                                       vad_filter=True)
            return " ".join(s.text for s in segments).strip()

        text = await asyncio.to_thread(run)
        return STTResult(text, "local", f"faster-whisper/{self.settings.local_whisper_model}",
                         int((time.perf_counter() - started) * 1000), language)

    async def transcribe(self, audio: bytes, filename: str = "audio.mp3", language: str | None = None,
                         prompt: str | None = None) -> STTResult:
        """language: BCP-47 like 'te-IN' or None to auto-detect.

        prompt: what the caller just asked. Whisper conditions on it, which matters most for the
        short answers owners give ("అవును", "हाँ जी", "ठीक है" were garbled without it)."""
        code = _lang_code(language)
        errors = []
        for name in self.providers:
            try:
                res = await (self._groq(audio, filename, code, prompt) if name == "groq"
                             else self._mlx(audio, code, prompt) if name == "mlx"
                             else self._local(audio, code, prompt))
                if (looks_hallucinated(res.text, language) or _too_long_for_audio(res.text, audio)
                        or echoes_prompt(res.text, prompt)):
                    res.text, res.model = "", res.model + " (discarded: invented text)"
                return res
            except Exception as exc:  # try the next provider
                errors.append(f"{name}: {exc}")
        raise STTError("No STT provider worked: " + ("; ".join(errors) or
                       "none configured (set GROQ_API_KEY, or `pip install mlx-whisper` on a Mac, or `pip install faster-whisper`)"))
