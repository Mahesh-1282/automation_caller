"""Deterministic stand-ins for the LLM, so persona tests run offline in milliseconds.

FakeLLM never helps with understanding (returns "unclear"), so the tests prove
the rule layer + state machines on their own. As the Layer-4 auditor it does an
honest, simple check: every proposed number must have been said by the owner,
and the owner's last turn must be a "yes".
"""
from __future__ import annotations

import re

from app.core.llm_router import LLMResult
from app.core.numbers import amounts, detect_intent_keywords, normalize_numbers


def _said_numbers(owner_lines: list[str]) -> set[int]:
    nums: set[int] = set()
    for line in owner_lines:
        for lang in ("te", "hi", "en"):
            n = normalize_numbers(line, lang)
            nums.update(amounts(n))
            nums.update(int(x) for x in re.findall(r"(?<![\d.])\d+(?![\d.])", n))
    return nums


class FakeLLM:
    def __init__(self, auditor_conf: float | None = None, fail_auditor: bool = False):
        self.auditor_conf = auditor_conf
        self.fail_auditor = fail_auditor
        self.audits = 0
        self.understand_calls = 0

    async def chat_json(self, messages, **kw):
        system = messages[0]["content"]
        if system.startswith("You audit"):
            self.audits += 1
            if self.fail_auditor:
                from app.core.llm_router import LLMError
                raise LLMError(["fake: down"])
            user = messages[1]["content"]
            transcript, proposed = user.split("PROPOSED:")
            owner = [ln[len("OWNER: "):] for ln in transcript.splitlines() if ln.startswith("OWNER: ")]
            if self.auditor_conf is not None:
                conf = self.auditor_conf
            else:
                claimed = {int(x) for ln in proposed.splitlines() if ":" in ln
                           for x in re.findall(r"(?<![\d.])\d+(?![\d.])", ln.split(":", 1)[1])}
                said = _said_numbers(owner)
                last_yes = bool(owner) and detect_intent_keywords(owner[-1]) == "yes"
                conf = 0.95 if claimed <= said and last_yes else 0.3
            return {"confidence": conf, "issues": []}, LLMResult("{}", "fake-auditor", "fake", 1)
        self.understand_calls += 1
        return {"intent": "unclear", "counts": {}, "value": None}, LLMResult("{}", "fake", "fake", 1)
