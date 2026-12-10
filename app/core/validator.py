"""4-layer validator: decides whether a call's result may update Tenent automatically.

    Layer 1  readback  – the owner heard every number read back and said "yes".
    Layer 2  range     – each count is 0..capacity (meta.total_beds, else the default bound).
    Layer 3  jump      – no suspicious change from what Tenent shows now (1 -> 18 free beds).
    Layer 4  auditor   – an independent LLM (a different provider when one is available)
                         reads the transcript and scores how sure it is that the proposed
                         numbers are what the owner said. If no LLM answers, the layer fails:
                         an unchecked call goes to review, never straight to the live site.

All four must pass for auto-update. Anything else -> admin review queue +
Telegram confirmation to the owner. Onboarding adds its own rules
(price band, price order, free <= total, consent) on top of the same four layers.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field

from app.core.llm_router import LLMError

AUDITOR_THRESHOLD = float(os.getenv("AUDITOR_THRESHOLD", "0.8"))
JUMP_FLOOR = 5          # a change of up to 5 beds is never "suspicious"
JUMP_RATIO = 0.5        # above that, more than half the capacity at once is
PRICE_MIN = int(os.getenv("PRICE_BAND_MIN", "2000"))
PRICE_MAX = int(os.getenv("PRICE_BAND_MAX", "25000"))


@dataclass
class ValidationReport:
    passed: bool
    layers: dict = field(default_factory=dict)   # readback/range/jump: bool, auditor: float | None
    flags: list[str] = field(default_factory=list)
    confidence: float = 0.0
    auditor: dict = field(default_factory=dict)  # provider, model, issues

    def to_json(self) -> dict:
        return asdict(self)


def _transcript_text(transcript: list[dict]) -> str:
    """Owner lines are shown with numbers as digits ('0 (full)'), exactly as the rules read them,
    plus the original words, so a small model does not have to translate Telugu/Hindi numbers."""
    lines = []
    for t in transcript:
        if t["role"] == "caller":
            lines.append(f"AGENT: {t['text']}")
        elif t.get("normalized") and t["normalized"] != t["text"]:
            lines.append(f"OWNER: {t['normalized']}   [said: {t['text']}]")
        else:
            lines.append(f"OWNER: {t['text']}")
    return "\n".join(lines)


async def _audit(llm, transcript: list[dict], claims: str, avoid: str | None) -> tuple[float | None, dict]:
    system = (
        "You audit phone calls made by an automated agent to hostel owners in India. Read the transcript "
        "(the owner may speak Telugu, Hindi, English or a mix; speech-to-text may contain small errors). "
        "Check EACH proposed line separately against what the owner said or confirmed when it was read back. "
        "'full' / 'no beds' means 0 free beds. "
        'Return ONLY JSON: {"items": [{"item": "<proposed line>", "matches": true|false}], '
        '"confidence": number 0..1, "issues": [short strings]}. Judge the numbers and facts, not the wording. '
        "matches=false if the number differs from what the owner said, or the owner never said or confirmed it."
    )
    user = f"TRANSCRIPT:\n{_transcript_text(transcript)}\n\nPROPOSED:\n{claims}"
    try:
        parsed, res = await llm.chat_json([{"role": "system", "content": system},
                                           {"role": "user", "content": user}], max_tokens=1200, avoid=avoid)
    except LLMError as exc:
        return None, {"error": str(exc)[:300]}
    try:
        conf = max(0.0, min(1.0, float(parsed.get("confidence"))))
    except (TypeError, ValueError):
        return None, {"error": f"bad auditor reply: {str(parsed)[:200]}"}
    items = [i for i in (parsed.get("items") or []) if isinstance(i, dict)]
    mismatches = [str(i.get("item"))[:120] for i in items if i.get("matches") is False]
    cleared = []
    for item in mismatches:  # a second, focused look at each flagged line only
        if await _confirm_line(llm, transcript, item, avoid):
            cleared.append(item)
    mismatches = [m for m in mismatches if m not in cleared]
    if mismatches:  # small models give a high score next to a mismatch they found; the mismatch wins
        conf = min(conf, 0.3)
    elif cleared:
        conf = max(conf, 0.85)
    return conf, {"provider": res.provider, "model": res.model, "issues": list(parsed.get("issues") or [])[:5],
                  "mismatches": mismatches, "cleared_on_recheck": cleared}


async def _confirm_line(llm, transcript: list[dict], item: str, avoid: str | None) -> bool:
    """Is this one statement exactly what the owner said or confirmed? If the model quotes the
    owner's number, it must equal the claimed one."""
    import re

    system = ("You check ONE statement against a phone call transcript between an agent and a hostel owner. "
              "'0 (full)' and 'full' mean 0. Return ONLY JSON: "
              '{"owner_number": the number the owner said or confirmed for this item (integer) or null, '
              '"statement_true": true|false}')
    user = f"TRANSCRIPT:\n{_transcript_text(transcript)}\n\nSTATEMENT: {item}"
    try:
        parsed, _ = await llm.chat_json([{"role": "system", "content": system},
                                         {"role": "user", "content": user}], max_tokens=120, avoid=avoid)
    except LLMError:
        return False
    claim_nums = [int(x) for x in re.findall(r"(?<![\d.])\d+(?![\d.])", item.split(":", 1)[-1])]
    if parsed.get("statement_true") is not True:
        return False
    try:
        said = int(parsed["owner_number"]) if parsed.get("owner_number") is not None else None
    except (TypeError, ValueError):
        return False
    return said is None or said in claim_nums  # a quoted number must be the claimed one


def _beds(n) -> str:
    return "0 beds free (full)" if n == 0 else f"{n} beds free now"


def _first_provider(outcome) -> str | None:
    calls = getattr(outcome, "llm_calls", None) or []
    return calls[0]["provider"] if calls else None


class Validator:
    def __init__(self, llm, default_max_beds: int = 25, auditor_threshold: float = AUDITOR_THRESHOLD):
        self.llm = llm
        self.default_max = default_max_beds
        self.threshold = auditor_threshold

    def cap(self, total_beds: int | None) -> int:
        return total_beds if total_beds and total_beds > 0 else self.default_max

    async def _layer4(self, report: ValidationReport, transcript, claims: str, outcome) -> None:
        conf, info = await _audit(self.llm, transcript, claims, _first_provider(outcome))
        report.layers["auditor"] = conf
        report.auditor = info
        if conf is None:
            report.flags.append("auditor_unavailable")
        elif conf < self.threshold:
            report.flags.append("low_auditor_confidence")

    def _finish(self, report: ValidationReport) -> ValidationReport:
        bools = [report.layers.get(k) for k in ("readback", "range", "jump")]
        conf = report.layers.get("auditor")
        report.passed = all(bools) and conf is not None and conf >= self.threshold and not report.flags
        report.confidence = round(conf or 0.0, 3)
        return report

    # ------------------------------------------------------------------ refresh
    async def validate_refresh(self, ctx, outcome) -> ValidationReport:
        r = ValidationReport(passed=False)
        r.layers["readback"] = bool(outcome.readback_confirmed and outcome.status == "confirmed")
        if not r.layers["readback"]:
            r.flags.append("not_confirmed_on_readback")

        r.layers["range"] = r.layers["jump"] = True
        for v in ctx.variants:
            if v.id not in outcome.counts:
                r.layers["range"] = False
                r.flags.append(f"missing_count:{v.id}")
                continue
            n, cap = outcome.counts[v.id], self.cap(v.total_beds)
            if not 0 <= n <= cap:
                r.layers["range"] = False
                r.flags.append(f"exceeds_max_capacity:{v.id}:{n}>{cap}")
            if abs(n - v.stock_count) > max(JUMP_FLOOR, JUMP_RATIO * cap):
                r.layers["jump"] = False
                r.flags.append(f"suspicious_jump:{v.id}:{v.stock_count}->{n}")

        if r.layers["readback"] and outcome.counts:
            claims = "\n".join(f"- {v.label}: {_beds(outcome.counts.get(v.id))}" for v in ctx.variants)
            await self._layer4(r, outcome.transcript, claims, outcome)
        else:
            r.layers["auditor"] = None  # nothing confirmed to audit; already failing
        return self._finish(r)

    # ------------------------------------------------------------------ onboarding
    async def validate_onboarding(self, data, outcome, price_band: tuple[int, int] | None = None) -> ValidationReport:
        """data: OnboardingData (rooms with price/total/free, consent ...)."""
        lo, hi = price_band or (PRICE_MIN, PRICE_MAX)
        r = ValidationReport(passed=False)
        r.layers["readback"] = bool(outcome.readback_confirmed)
        if not r.layers["readback"]:
            r.flags.append("not_confirmed_on_readback")
        if not data.consent.get("listing"):
            r.flags.append("no_listing_consent")

        r.layers["range"] = r.layers["jump"] = True
        if not data.rooms:
            r.layers["range"] = False
            r.flags.append("no_rooms")
        for room in data.rooms:
            label, total, free, price = room.label, room.total_beds, room.free_beds, room.price
            if price is None or not lo <= price <= hi:
                r.layers["range"] = False
                r.flags.append(f"price_out_of_band:{label}:{price}")
            if total is None or not 1 <= total <= 200:
                r.layers["range"] = False
                r.flags.append(f"total_beds_invalid:{label}:{total}")
            if free is None or free < 0 or (total is not None and free > total):
                r.layers["range"] = False
                r.flags.append(f"free_exceeds_total:{label}:{free}>{total}")
        # single >= 2 sharing >= 3 sharing ... in rent
        ordered = sorted((x for x in data.rooms if x.sharing and x.price), key=lambda x: x.sharing)
        for a, b in zip(ordered, ordered[1:]):
            if b.price > a.price:
                r.layers["jump"] = False
                r.flags.append(f"price_order:{a.label}={a.price}<{b.label}={b.price}")
        if data.deposit is not None and not 0 <= data.deposit <= 100000:
            r.layers["range"] = False
            r.flags.append(f"deposit_out_of_range:{data.deposit}")

        if r.layers["readback"] and data.rooms:
            await self._layer4(r, outcome.transcript, data.claims_text(), outcome)
        else:
            r.layers["auditor"] = None
        return self._finish(r)
