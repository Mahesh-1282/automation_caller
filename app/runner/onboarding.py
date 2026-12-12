"""One onboarding call, end to end (Tenent brief §1.2).

due-onboarding lead -> just-in-time phone lookup (kept in memory only) ->
policy (window, opt-out, 3/30 days, 1/day per lead) -> call -> validator ->
  consent + read-back : POST /onboard -> Tenent creates owner + *pending* listing,
                        returns claim_url (the owner adds photos on Telegram;
                        an admin approves before anything goes live)
  anything else       : POST /lead-status (declined, not_owner + referred_phone,
                        wrong_number, already_listed, callback, no_answer, unreachable)
Opt-out: automation_opt_outs + POST /opt-out (Tenent marks the lead opted_out).

If the validator flags something but the owner gave consent and confirmed the
read-back, the listing is still created as pending, with validation_report.passed
= false and the flags, so the admin sees exactly what to check. Without listing
consent or read-back nothing is created.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.onboarding import OnboardingContext, OnboardingSession
from app.core.validator import Validator
from app.integrations.tenent_client import TenentError
from app.privacy import phone_hash, to_e164
from app.runner import policy
from app.transports.base import run_call

JOBS = "automation_onboarding_jobs"
STATUS_TO_LEAD = {"declined": "declined", "not_owner": "not_owner", "wrong_number": "wrong_number",
                  "already_listed": "already_listed", "callback": "callback", "dropped": "no_answer",
                  "unconfirmed": "callback", "not_running": "wrong_number"}
STATUS_TO_JOB = {"declined": "declined", "not_owner": "not_owner", "wrong_number": "wrong_number",
                 "already_listed": "cancelled", "opted_out": "opted_out", "not_running": "wrong_number"}


def build_payload(lead: dict, session: OnboardingSession, phone: str, call_log_id: str, report) -> dict:
    d = session.data
    return {
        "idempotency_key": call_log_id,
        "lead_id": lead["lead_id"],
        "call_log_id": call_log_id,
        "phone_e164": phone,
        "language": session.ctx.language,
        "owner_name": d.owner_name,
        "role": d.role,
        "pg_name": d.pg_name,
        "gender": d.gender,
        "area_text": d.area_text,
        "area_slug": lead.get("area_slug"),
        "rooms": [{"label": r.label, "price": r.price, "total_beds": r.total_beds, "free_beds": r.free_beds}
                  for r in d.rooms],
        "food": {"available": bool(d.food_available), "meals": d.meals, "type": d.food_type},
        "amenities": d.amenities,
        "cost": {k: v for k, v in {"deposit": d.deposit}.items() if v is not None},
        "rules": {k: v for k, v in {"entry_time": d.entry_time}.items() if v},
        "consent": {**d.consent, "recorded_at": datetime.now(policy.IST).isoformat(timespec="seconds"),
                    "evidence": {"call_log_id": call_log_id, "transcript_turn": d.consent_turns.get("listing"),
                                 "audio_url": None}},
        "validation_report": {"passed": report.passed, "layers": report.layers, "flags": report.flags},
        "confidence": report.confidence,
    }


async def run_onboarding(lead: dict, *, owner, llm, tenent, store, settings, places=None,
                         phone_override: str | None = None, display_name_override: str = "",
                         transport_mode: str = "simulator", now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    lead_id = lead["lead_id"]
    lang = lead.get("language_guess") if lead.get("language_guess") in ("te-IN", "hi-IN", "en-IN") else "te-IN"
    base = {"lead_id": lead_id, "flags": []}

    # 1. phone, just in time; never stored, never logged
    display_name = display_name_override
    if phone_override:
        phone = to_e164(phone_override)
    elif places:
        contact = await places.contact(lead.get("place_id") or lead_id)
        phone, display_name = contact.phone_e164, contact.display_name
    else:
        return {**base, "decision": "skipped", "reason": "no_phone_source"}
    if not phone:
        await _lead_status(tenent, base, f"nophone-{lead_id}-{now.date()}", lead_id, "unreachable",
                           note="no phone number on Google")
        return {**base, "decision": "unreachable", "reason": "no_phone"}

    h = phone_hash(phone, settings.caller_pepper)
    ok, why = policy.can_call(store, phone_e164=phone, phone_hash=h, now=now, lead_id=lead_id)
    if not ok:
        return {**base, "decision": "skipped", "reason": why}

    job = store.onboarding_job(lead_id, h, lang)
    attempt = int(job.get("attempt_count") or 0) + 1
    store.update_job(JOBS, job["id"], {"status": "calling", "attempt_count": attempt})
    call_log_id = str(uuid.uuid4())
    started = datetime.now(timezone.utc)
    log = {"id": call_log_id, "job_id": job["id"], "lead_place_id": lead_id, "phone_hash": h,
           "transport_mode": transport_mode, "transcript": [], "extracted_payload": {}, "readback_confirmed": False,
           "consent": {}, "validation_report": {}, "providers": {}}
    base["call_log_id"] = call_log_id

    if not await owner.answer():
        nxt = policy.next_retry("no_answer", attempt, now)
        store.save_onboarding_call_log({**log, "decision": "no_answer", "duration_sec": 0})
        store.update_job(JOBS, job["id"], {"status": "retry_scheduled" if nxt else "failed",
                                           "next_attempt_at": (nxt or now).isoformat()})
        await _lead_status(tenent, base, call_log_id, lead_id, "no_answer" if nxt else "unreachable",
                           next_call_at=nxt.isoformat() if nxt else None)
        return {**base, "decision": "no_answer" if nxt else "unreachable",
                "next_attempt_at": nxt.isoformat() if nxt else None}

    amenities = []
    try:
        amenities = [(a["key"], a["label"]) for a in await tenent.amenities()]
    except (TenentError, KeyError, TypeError) as exc:
        base["flags"].append(f"amenities_fallback:{getattr(exc, 'status', '')}")
    ctx = OnboardingContext(lead_id=lead_id, language=lang, pg_name=display_name,
                            area_name=lead.get("area_name") or "", amenities=amenities)
    session = OnboardingSession(ctx, llm)
    outcome = await run_call(session, owner)
    log.update(transcript=outcome.transcript, readback_confirmed=outcome.readback_confirmed,
               duration_sec=int((datetime.now(timezone.utc) - started).total_seconds()),
               extracted_payload=session.result(), consent=session.data.consent,
               providers={"llm": outcome.llm_calls[:1], "notes": outcome.notes})
    result = {**base, "status": outcome.status, "data": session.result()}
    job_fields: dict = {"status": STATUS_TO_JOB.get(outcome.status, "completed")}

    if outcome.status == "completed":
        report = await Validator(llm, settings.default_max_beds_per_variant).validate_onboarding(session.data, outcome)
        log.update(validation_report=report.to_json(), confidence_score=report.confidence)
        result["flags"] += report.flags
        if session.data.consent.get("listing") and outcome.readback_confirmed:
            try:
                created = await tenent.post_onboard(build_payload(lead, session, phone, call_log_id, report))
                log["listing_id"] = created.get("listing_id")
                job_fields["result_listing_id"] = created.get("listing_id")
                result.update(listing_id=created.get("listing_id"), claim_url=created.get("claim_url"))
                decision = "onboarded" if report.passed else "flagged_for_review"
            except TenentError as exc:
                result["flags"].append(f"tenent_onboard_failed:{exc.status}")
                decision, job_fields = "failed", {"status": "failed", "last_error": str(exc)[:300]}
        else:
            decision = "declined"
    elif outcome.status == "opted_out":
        decision = "opted_out"
        store.record_opt_out(phone, reason="asked on onboarding call", source="call")
        try:
            await tenent.post_opt_out(idempotency_key=call_log_id, phone_e164=phone, reason="asked on onboarding call")
        except TenentError as exc:
            result["flags"].append(f"tenent_opt_out_failed:{exc.status}")
    else:
        # "we closed / sold the PG" has no column value of its own: it is a lead that is not a running PG
        decision = {"dropped": "dropped", "unconfirmed": "callback_requested", "callback": "callback_requested",
                    "not_running": "wrong_number"}.get(
            outcome.status, outcome.status)
        nxt = None
        if outcome.status in ("callback", "dropped", "unconfirmed"):
            last_owner = next((t.get("normalized", t["text"]) for t in reversed(outcome.transcript)
                               if t["role"] == "owner"), "")
            kind = "callback" if outcome.status != "dropped" else "dropped"
            nxt = policy.next_retry(kind, attempt, now, policy.callback_time_from_text(last_owner, now))
            job_fields = {"status": "retry_scheduled" if nxt else "failed", "next_attempt_at": (nxt or now).isoformat()}
            result["next_attempt_at"] = nxt.isoformat() if nxt else None
        lead_status = STATUS_TO_LEAD.get(outcome.status, "callback")
        if outcome.status == "dropped" and not nxt:
            lead_status = "unreachable"
        await _lead_status(tenent, result, call_log_id, lead_id, lead_status,
                           next_call_at=nxt.isoformat() if nxt else None,
                           note="; ".join(outcome.notes)[:300] or None,
                           referred_phone=session.data.referred_phone)

    log["decision"] = decision
    store.save_onboarding_call_log(log)
    store.update_job(JOBS, job["id"], job_fields)
    result["decision"] = decision
    return result


async def _lead_status(tenent, result: dict, key: str, lead_id: str, status: str, **kw) -> None:
    try:
        await tenent.post_lead_status(idempotency_key=f"lead-{key}", lead_id=lead_id, status=status, **kw)
    except TenentError as exc:
        result["flags"].append(f"tenent_lead_status_failed:{exc.status}")
