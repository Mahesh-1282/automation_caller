"""Phone-number handling (DPDP Act 2023 / Google Maps terms).

* Logs and job rows keep sha256(E.164 + CALLER_PEPPER), never the number.
* A number fetched from Google is used for one call and never written anywhere.
* The only places a raw number is kept on purpose: automation_opt_outs (to block
  it) and what the owner consented to list on Tenent.
"""
from __future__ import annotations

import hashlib
import re


def to_e164(phone: str, default_cc: str = "91") -> str | None:
    """'098480 22338' / '+91 98480-22338' / '9848022338' -> '+919848022338'; None if not a valid number."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if phone.strip().startswith("+"):
        return f"+{digits}" if 8 <= len(digits) <= 15 else None
    if digits.startswith("0"):
        digits = digits.lstrip("0")
    if len(digits) == 10:
        digits = default_cc + digits
    return f"+{digits}" if 11 <= len(digits) <= 15 else None


def phone_hash(e164: str, pepper: str) -> str:
    if not pepper:
        raise ValueError("CALLER_PEPPER is not set: refusing to hash phones without it (see .env.example)")
    return hashlib.sha256((e164 + pepper).encode()).hexdigest()


def mask(e164: str) -> str:
    """For console output only: '+91******2338'."""
    return e164[:3] + "*" * max(0, len(e164) - 7) + e164[-4:] if e164 else ""
