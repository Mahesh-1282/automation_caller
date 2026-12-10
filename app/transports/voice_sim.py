"""VoiceOwner: a scripted owner whose words go through real speech.

caller text --edge-tts (female)--> mp3          (what the owner would hear)
owner line  --edge-tts (male)----> mp3 --Whisper--> text --> session
So speech-recognition mistakes are part of every simulated call. All audio is
saved to out_dir, plus call.mp3 with the whole call stitched together.
"""
from __future__ import annotations

from pathlib import Path

from app.transports.base import ScriptedOwner


class VoiceOwner(ScriptedOwner):
    def __init__(self, lines: list[str], language: str, tts, stt, out_dir: Path, picks_up: bool = True):
        super().__init__(lines, picks_up, repeat_on_sorry=True)
        self.language, self.tts, self.stt, self.out_dir = language, tts, stt, out_dir
        self.turn = 0
        self.parts: list[bytes] = []
        self.stt_log: list[dict] = []
        out_dir.mkdir(parents=True, exist_ok=True)

    async def _speak(self, text: str, who: str) -> bytes:
        rate = "-20%" if who == "owner" and self.repeating else "+0%"  # a repeat is said more slowly
        res = await self.tts.synthesize(text, language=self.language, gender="female" if who == "caller" else "male",
                                        rate=rate)
        (self.out_dir / f"{self.turn:02d}_{who}.mp3").write_bytes(res.audio)
        self.parts.append(res.audio)
        return res.audio

    async def reply(self, caller_text: str) -> str | None:
        self.turn += 1
        await self._speak(caller_text, "caller")
        line = await super().reply(caller_text)
        if line is None:
            return None
        audio = await self._speak(line, "owner")
        if not self.stt:
            return line
        res = await self.stt.transcribe(audio, f"{self.turn:02d}_owner.mp3", language=self.language,
                                        prompt=caller_text)
        self.stt_log.append({"said": line, "heard": res.text, "model": res.model, "ms": res.latency_ms,
                             "repeat": self.repeating})
        return res.text

    async def finish(self, closing_text: str | None) -> Path:
        if closing_text:
            self.turn += 1
            await self._speak(closing_text, "caller")
        path = self.out_dir / "call.mp3"
        path.write_bytes(b"".join(self.parts))
        import json
        (self.out_dir / "stt.json").write_text(json.dumps(self.stt_log, indent=1, ensure_ascii=False))
        return path
