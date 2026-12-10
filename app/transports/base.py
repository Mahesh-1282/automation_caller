"""Transport layer: who is on the other end of the line.

A session (refresh CallSession or OnboardingSession) only turns owner text into
caller text. A transport carries that text to an owner and back:

  * ScriptedOwner   – text simulator (tests, --text self-test, fake Tenent runs)
  * VoiceOwner      – the same script, but spoken with edge-tts and heard back
                      through Whisper, so speech errors are part of the test
  * browser mic     – app/web.py (M4): a real person talks through the browser
  * telephony       – M5, Exotel/Plivo. Needs a DLT-registered 140/1600 number first.
"""
from __future__ import annotations

from typing import Protocol


class OwnerLine(Protocol):
    async def answer(self) -> bool:
        """Did anyone pick up?"""

    async def reply(self, caller_text: str) -> str | None:
        """Hear the caller, return what the owner says; None = hung up."""


SORRY_PREFIXES = ("Sorry, I didn't catch", "క్షమించండి సార్, సరిగ్గా వినపడలేదు", "క్షమించండి, నంబర్",
                  "माफ़ कीजिए, ठीक से सुनाई नहीं दिया", "माफ़ कीजिए, संख्या")


class ScriptedOwner:
    """Plays fixed lines in order. Runs out -> hangs up. picks_up=False -> no answer.

    repeat_on_sorry: when the caller says it didn't catch the answer, say the same line
    again (as a real owner would) instead of moving on. Off for text tests, where a
    re-ask means the rules failed and the test should show it."""

    def __init__(self, lines: list[str], picks_up: bool = True, repeat_on_sorry: bool = False):
        self.lines = list(lines)
        self.picks_up = picks_up
        self.repeat_on_sorry = repeat_on_sorry
        self.heard: list[str] = []
        self.last: str | None = None
        self.repeating = False

    async def answer(self) -> bool:
        return self.picks_up

    async def reply(self, caller_text: str) -> str | None:
        self.heard.append(caller_text)
        self.repeating = bool(self.repeat_on_sorry and self.last and caller_text.startswith(SORRY_PREFIXES))
        if self.repeating:
            return self.last
        self.last = self.lines.pop(0) if self.lines else None
        return self.last


async def run_call(session, owner: OwnerLine, max_turns: int = 90):
    """Drive one call to the end. Returns the session's outcome."""
    text = session.opening()
    for _ in range(max_turns):
        if session.done:
            break
        said = await owner.reply(text)
        if said is None:
            session.hangup()
            break
        text = await session.handle(said)
    if session.done and hasattr(owner, "heard"):
        owner.heard.append(text)  # the closing line
    if not session.done:
        session.hangup()
    return session.outcome
