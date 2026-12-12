"""One refresh call, end to end (Tenent brief §1.1).

due-refresh item -> policy check -> call -> 4-layer validator ->
  all pass : POST /stock (confirm) -> Tenent rebuilds the snapshot + fires student alerts
  else     : review row + POST /review -> Tenent asks the owner on Telegram (✓ / ✗)
Opt-out, busy, drop and no-answer are logged and scheduled per app/runner/policy.py.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.conversation import CallContext, CallSession, Variant
from app.core.validator import Validator
from app.integrations.tenent_client import TenentError
from app.privacy import phone_hash, to_e164
from app.runner import policy
from app.transports.base import run_call

JOBS = "automation_call_jobs"


def context_from_item(item: dict) -> CallContext:
    lang = item.get("language_pref") or "te-IN"
    if lang not in ("te-IN", "hi-IN", "en-IN"):
        lang = "te-IN"
    return CallContext(
        listing_id=item["listing_id"], hostel_name=item.get("title") or "your hostel",
        owner_name=item.get("owner_name") or "", language=lang,
        variants=[Variant(v["variant_id"], v["label"], int(v.get("stock_count") or 0), v.get("total_beds"))
                  for v in item["variants"]])


def _payload(ctx: CallContext, counts: dict[str, int]) -> dict:
    return {v.id: {"label": v.label, "before": v.stock_count, "reported": counts.get(v.id)}
            for v in ctx.variants if v.id in counts}


async def run_refresh(item: dict, *, owner, llm, tenent, store, settings, transport_mode: str = "simulator",
                      now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    phone = to_e164(item.get("phone_e164") or "")
    if not phone:
        return {"decision": "skipped", "reason": "no_valid_phone", "listing_id": item.get("listing_id")}
    h = phone_hash(phone, settings.caller_pepper)
    ok, why = policy.can_call(store, phone_e164=phone, phone_hash=h, now=now)
    if not ok:
        return {"decision": "skipped", "reason": why, "listing_id": item["listing_id"]}

    ctx = context_from_item(item)
    job = store.refresh_job(ctx.listing_id, item.get("owner_id"), h, ctx.language)
    attempt = int(job.get("attempt_count") or 0) + 1
    store.update_job(JOBS, job["id"], {"status": "calling", "attempt_count": attempt})
    call_log_id = str(uuid.uuid4())
    started = datetime.now(timezone.utc)

    log = {"id": call_log_id, "job_id": job["id"], "listing_id": ctx.listing_id, "transport_mode": transport_mode,
           "phone_hash": h, "transcript": [], "extracted_payload": {}, "readback_confirmed": False,
           "validation_report": {}, "providers": {}}
    result = {"call_log_id": call_log_id, "listing_id": ctx.listing_id, "flags": []}

    if not await owner.answer():
        nxt = policy.next_retry("no_answer", attempt, now)
        store.save_call_log({**log, "decision": "no_answer", "duration_sec": 0})
        store.update_job(JOBS, job["id"], {"status": "retry_scheduled" if nxt else "failed",
                                           "next_attempt_at": (nxt or now).isoformat(),
                                           "last_error": None if nxt else "unreachable"})
        return {**result, "decision": "no_answer", "next_attempt_at": nxt.isoformat() if nxt else None}

    session = CallSession(ctx, llm)
    outcome = await run_call(session, owner)
    log.update(transcript=outcome.transcript, duration_sec=int((datetime.now(timezone.utc) - started).total_seconds()),
               readback_confirmed=outcome.readback_confirmed,
               providers={"llm": outcome.llm_calls[:1], "notes": outcome.notes})

    job_fields: dict = {"status": "completed"}
    if outcome.status == "opted_out":
        decision = "opted_out"
        store.record_opt_out(phone, reason="asked on call", source="call", owner_id=item.get("owner_id"))
        try:
            await tenent.post_opt_out(idempotency_key=call_log_id, phone_e164=phone, reason="asked on call")
        except TenentError as exc:
            result["flags"].append(f"tenent_opt_out_failed:{exc.status}")
        job_fields = {"status": "opted_out"}
    elif outcome.status in ("callback", "dropped"):
        decision = "callback_requested" if outcome.status == "callback" else "rejected_no_change"
        last_owner = next((t.get("normalized", t["text"]) for t in reversed(outcome.transcript) if t["role"] == "owner"), "")
        nxt = policy.next_retry(outcome.status, attempt, now, policy.callback_time_from_text(last_owner, now))
        job_fields = {"status": "retry_scheduled" if nxt else "failed",
                      "next_attempt_at": (nxt or now).isoformat()}
        result["next_attempt_at"] = nxt.isoformat() if nxt else None
    elif outcome.status in ("closed", "wrong_number"):
        # "we sold / closed the hostel" or "wrong number": never change the listing automatically. A person checks.
        decision = "flagged_for_review"
        said = next((t["text"] for t in reversed(outcome.transcript) if t["role"] == "owner"), "")
        log["extracted_payload"] = {"listing_closed": outcome.status == "closed",
                                    "phone_wrong": outcome.status == "wrong_number", "owner_said": said[:300]}
        result["flags"] = ["owner_says_closed" if outcome.status == "closed" else "wrong_number_on_listing"]
    else:
        counts = outcome.counts if outcome.status == "confirmed" else dict(session.draft)
        log["extracted_payload"] = _payload(ctx, counts)
        report = await Validator(llm, settings.default_max_beds_per_variant).validate_refresh(ctx, outcome)
        log.update(validation_report=report.to_json(), confidence_score=report.confidence)
        result["flags"] = list(report.flags)
        if report.passed:
            try:
                await tenent.post_stock(idempotency_key=call_log_id, listing_id=ctx.listing_id, call_log_id=call_log_id,
                                        variants=[{"variant_id": vid, "stock_count": n} for vid, n in counts.items()],
                                        confirm=True)
                decision = "auto_updated"
            except TenentError as exc:
                result["flags"].append(f"tenent_stock_failed:{exc.status}")
                decision = "flagged_for_review"
        elif counts:
            decision = "flagged_for_review"
        else:
            decision = "rejected_no_change"

    log["decision"] = decision
    store.save_call_log(log)
    if decision == "flagged_for_review":
        proposed = log["extracted_payload"]
        store.save_review({"call_log_id": call_log_id, "listing_id": ctx.listing_id,
                           "proposed_changes": proposed, "flag_reasons": result["flags"]})
        try:
            await tenent.post_review(idempotency_key=f"review-{call_log_id}", call_log_id=call_log_id,
                                     listing_id=ctx.listing_id, proposed_changes=proposed,
                                     flag_reasons=result["flags"])
        except TenentError as exc:
            result["flags"].append(f"tenent_review_failed:{exc.status}")
    store.update_job(JOBS, job["id"], job_fields)
    return {**result, "decision": decision, "status": outcome.status, "counts": outcome.counts or dict(session.draft)}
