"""When the caller may dial (TRAI/TCCCPR practice + Tenent brief §3).

* 10:00-19:30 IST, Monday to Saturday, never on a national holiday.
* At most 3 attempts per number per 30 days (refresh + onboarding together).
* At most 1 onboarding call per lead per day.
* No answer: 2 attempts at least 24 h apart, then "unreachable".
* Busy / "call later": the time the owner asked for, pulled inside the window.
* Opted-out numbers are never dialled.

Holidays: Republic Day, Independence Day and Gandhi Jayanti are fixed. Festival
holidays move every year, so they are read from holidays.txt (one YYYY-MM-DD per
line); keep it up to date from the central government holiday list.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from app.config import ROOT

IST = timezone(timedelta(hours=5, minutes=30))
WINDOW_START = time(10, 0)
WINDOW_END = time(19, 30)
MAX_ATTEMPTS_30D = 3
NO_ANSWER_ATTEMPTS = 2
NO_ANSWER_GAP = timedelta(hours=24)
HOLIDAYS_FILE = ROOT / "holidays.txt"
FIXED_HOLIDAYS = {(1, 26), (8, 15), (10, 2)}


def _extra_holidays(path: Path = HOLIDAYS_FILE) -> set[date]:
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return set()
    out = set()
    for line in lines:
        line = line.split("#")[0].strip()
        if line:
            out.add(date.fromisoformat(line))
    return out


def is_holiday(d: date, extra: set[date] | None = None) -> bool:
    return (d.month, d.day) in FIXED_HOLIDAYS or d in (extra if extra is not None else _extra_holidays())


def in_window(now: datetime, extra: set[date] | None = None) -> bool:
    local = now.astimezone(IST)
    return (local.weekday() < 6 and not is_holiday(local.date(), extra)
            and WINDOW_START <= local.time() < WINDOW_END)


def into_window(when: datetime, extra: set[date] | None = None) -> datetime:
    """The first allowed moment at or after `when`."""
    extra = extra if extra is not None else _extra_holidays()
    local = when.astimezone(IST)
    for _ in range(30):
        if in_window(local, extra):
            return local
        if local.weekday() < 6 and not is_holiday(local.date(), extra) and local.time() < WINDOW_START:
            local = local.replace(hour=WINDOW_START.hour, minute=WINDOW_START.minute, second=0, microsecond=0)
        else:
            local = (local + timedelta(days=1)).replace(hour=WINDOW_START.hour, minute=WINDOW_START.minute,
                                                        second=0, microsecond=0)
    raise RuntimeError("no calling window in the next 30 days (check holidays.txt)")


def next_retry(status: str, attempt_no: int, now: datetime, callback_at: datetime | None = None,
               extra: set[date] | None = None) -> datetime | None:
    """When to try again after an attempt, or None = stop (unreachable / final)."""
    if status == "no_answer":
        return into_window(now + NO_ANSWER_GAP, extra) if attempt_no < NO_ANSWER_ATTEMPTS else None
    if status == "callback":
        return into_window(callback_at if callback_at and callback_at > now else now + timedelta(hours=2), extra)
    if status == "dropped":
        return into_window(now + timedelta(hours=1), extra) if attempt_no < NO_ANSWER_ATTEMPTS else None
    return None


def can_call(store, *, phone_e164: str, phone_hash: str, now: datetime,
             lead_id: str | None = None) -> tuple[bool, str]:
    """Checked right before every dial."""
    if not in_window(now):
        return False, "outside_call_window"
    if store.is_opted_out(phone_e164):
        return False, "opted_out"
    if store.attempts_since(phone_hash, now - timedelta(days=30)) >= MAX_ATTEMPTS_30D:
        return False, "max_attempts_30d"
    if lead_id:
        last = store.last_onboarding_attempt(lead_id)
        if last and last.astimezone(IST).date() == now.astimezone(IST).date():
            return False, "already_called_today"
    return True, "ok"


def callback_time_from_text(normalized: str, now: datetime) -> datetime | None:
    """'call after 6 pm' / 'saayantram 6 ki' -> today/tomorrow 18:00 IST (rough, the window still applies)."""
    from app.core.numbers import parse_time  # local import: numbers has no runner dependency

    t = parse_time(normalized)
    if not t or t == "No restriction":
        return None
    hh, rest = t.split(":")
    mins, suffix = rest.split()
    h = int(hh) % 12 + (12 if suffix == "PM" else 0)
    local = now.astimezone(IST)
    target = local.replace(hour=h, minute=int(mins), second=0, microsecond=0)
    return target if target > local else target + timedelta(days=1)
