"""Where the caller keeps its own state: jobs, call logs, reviews, opt-outs.

Two interchangeable backends:
  * SupabaseStore – the automation_* tables (migrations 001 + 002) through PostgREST
    with the service-role key. SELECT / INSERT / UPDATE only: no delete exists here.
  * JsonStore     – runtime/store.json, for the simulator, tests and before the
    migrations are applied.

Phones: job and log rows carry sha256(E.164 + pepper) ("sha256:<hex>" in the
refresh table's phone column). Only automation_opt_outs holds raw numbers, because
blocking a number needs the number.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import RUNTIME_DIR


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


class JsonStore:
    kind = "json"

    def __init__(self, path: Path = RUNTIME_DIR / "store.json"):
        self.path = path
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        for k in ("opt_outs", "refresh_jobs", "onboarding_jobs"):
            data.setdefault(k, {})
        for k in ("call_logs", "onboarding_call_logs", "reviews"):
            data.setdefault(k, [])
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str))

    # ---- opt-outs
    def is_opted_out(self, phone_e164: str) -> bool:
        row = self._load()["opt_outs"].get(phone_e164)
        return bool(row and not row.get("revoked_at"))

    def record_opt_out(self, phone_e164: str, reason: str, source: str = "call", owner_id: str | None = None) -> None:
        with self._lock:
            d = self._load()
            d["opt_outs"][phone_e164] = {"owner_id": owner_id, "reason": reason, "source": source,
                                         "created_at": now_iso(), "revoked_at": None}
            self._save(d)

    # ---- attempts
    def attempts_since(self, phone_hash: str, since: datetime) -> int:
        d = self._load()
        return sum(1 for log in d["call_logs"] + d["onboarding_call_logs"]
                   if log.get("phone_hash") == phone_hash and _parse(log["created_at"]) >= since)

    def last_onboarding_attempt(self, lead_id: str) -> datetime | None:
        times = [_parse(x["created_at"]) for x in self._load()["onboarding_call_logs"] if x.get("lead_place_id") == lead_id]
        return max(times) if times else None

    # ---- jobs
    def refresh_job(self, listing_id: str, owner_id: str | None, phone_hash: str, language: str) -> dict:
        with self._lock:
            d = self._load()
            for job in d["refresh_jobs"].values():
                if job["listing_id"] == listing_id and job["status"] in ("queued", "retry_scheduled", "calling"):
                    return job
            job = {"id": str(uuid.uuid4()), "listing_id": listing_id, "owner_id": owner_id,
                   "phone": f"sha256:{phone_hash}", "language_pref": language, "status": "queued",
                   "attempt_count": 0, "max_attempts": 2, "next_attempt_at": now_iso(), "created_at": now_iso()}
            d["refresh_jobs"][job["id"]] = job
            self._save(d)
            return job

    def onboarding_job(self, lead_place_id: str, phone_hash: str | None, language: str) -> dict:
        with self._lock:
            d = self._load()
            for job in d["onboarding_jobs"].values():
                if job["lead_place_id"] == lead_place_id and job["status"] in ("queued", "retry_scheduled", "calling"):
                    return job
            job = {"id": str(uuid.uuid4()), "lead_place_id": lead_place_id, "phone_hash": phone_hash,
                   "language_pref": language, "status": "queued", "attempt_count": 0, "max_attempts": 2,
                   "next_attempt_at": now_iso(), "created_at": now_iso()}
            d["onboarding_jobs"][job["id"]] = job
            self._save(d)
            return job

    def update_job(self, table: str, job_id: str, fields: dict) -> None:
        key = {"automation_call_jobs": "refresh_jobs", "automation_onboarding_jobs": "onboarding_jobs"}[table]
        with self._lock:
            d = self._load()
            d[key][job_id].update(fields, updated_at=now_iso())
            self._save(d)

    # ---- logs / reviews
    def save_call_log(self, log: dict) -> str:
        return self._append("call_logs", log)

    def save_onboarding_call_log(self, log: dict) -> str:
        return self._append("onboarding_call_logs", log)

    def save_review(self, review: dict) -> str:
        return self._append("reviews", review)

    def _append(self, key: str, row: dict) -> str:
        with self._lock:
            d = self._load()
            row = {"id": row.get("id") or str(uuid.uuid4()), "created_at": now_iso(), **row}
            d[key].append(row)
            self._save(d)
            return row["id"]


class SupabaseStore:
    """PostgREST, service role. Insert/select/update only."""
    kind = "supabase"
    TABLES = ("automation_call_jobs", "automation_call_logs", "automation_call_reviews", "automation_opt_outs",
              "automation_onboarding_jobs", "automation_onboarding_call_logs")

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/rest/v1"
        self.h = {"apikey": service_key, "Authorization": f"Bearer {service_key}", "Content-Type": "application/json"}
        self.c = client or httpx.Client(timeout=20)

    def missing_tables(self) -> list[str]:
        return [t for t in self.TABLES if self.c.get(f"{self.base}/{t}", headers=self.h, params={"limit": 0}).status_code != 200]

    def _get(self, table: str, params: dict) -> list[dict]:
        r = self.c.get(f"{self.base}/{table}", headers=self.h, params=params)
        r.raise_for_status()
        return r.json()

    def _insert(self, table: str, row: dict, upsert_on: str | None = None) -> dict:
        headers = {**self.h, "Prefer": "return=representation"}
        params = {}
        if upsert_on:
            headers["Prefer"] += ",resolution=merge-duplicates"
            params["on_conflict"] = upsert_on
        r = self.c.post(f"{self.base}/{table}", headers=headers, params=params, content=json.dumps(row, default=str))
        r.raise_for_status()
        return r.json()[0]

    def _update(self, table: str, row_id: str, fields: dict) -> None:
        r = self.c.patch(f"{self.base}/{table}", headers=self.h, params={"id": f"eq.{row_id}"},
                         content=json.dumps(fields, default=str))
        r.raise_for_status()

    def is_opted_out(self, phone_e164: str) -> bool:
        return bool(self._get("automation_opt_outs", {"phone": f"eq.{phone_e164}", "revoked_at": "is.null",
                                                      "select": "phone"}))

    def record_opt_out(self, phone_e164: str, reason: str, source: str = "call", owner_id: str | None = None) -> None:
        self._insert("automation_opt_outs", {"phone": phone_e164, "reason": reason, "source": source,
                                             "owner_id": owner_id, "revoked_at": None}, upsert_on="phone")

    def attempts_since(self, phone_hash: str, since: datetime) -> int:
        refresh = self._get("automation_call_logs", {
            "select": "id,automation_call_jobs!inner(phone)", "automation_call_jobs.phone": f"eq.sha256:{phone_hash}",
            "created_at": f"gte.{since.isoformat()}"})
        onboarding = self._get("automation_onboarding_call_logs", {
            "select": "id", "phone_hash": f"eq.{phone_hash}", "created_at": f"gte.{since.isoformat()}"})
        return len(refresh) + len(onboarding)

    def last_onboarding_attempt(self, lead_id: str) -> datetime | None:
        rows = self._get("automation_onboarding_call_logs", {"select": "created_at", "lead_place_id": f"eq.{lead_id}",
                                                              "order": "created_at.desc", "limit": 1})
        return _parse(rows[0]["created_at"]) if rows else None

    def refresh_job(self, listing_id: str, owner_id: str | None, phone_hash: str, language: str) -> dict:
        rows = self._get("automation_call_jobs", {"listing_id": f"eq.{listing_id}",
                                                  "status": "in.(queued,retry_scheduled,calling)", "limit": 1})
        if rows:
            return rows[0]
        return self._insert("automation_call_jobs", {"listing_id": listing_id, "owner_id": owner_id,
                                                     "phone": f"sha256:{phone_hash}", "language_pref": language})

    def onboarding_job(self, lead_place_id: str, phone_hash: str | None, language: str) -> dict:
        rows = self._get("automation_onboarding_jobs", {"lead_place_id": f"eq.{lead_place_id}",
                                                        "status": "in.(queued,retry_scheduled,calling)", "limit": 1})
        if rows:
            return rows[0]
        return self._insert("automation_onboarding_jobs", {"lead_place_id": lead_place_id, "phone_hash": phone_hash,
                                                           "language_pref": language})

    def update_job(self, table: str, job_id: str, fields: dict) -> None:
        self._update(table, job_id, {**fields, "updated_at": now_iso()})

    def save_call_log(self, log: dict) -> str:
        log = {k: v for k, v in log.items() if k != "phone_hash"}  # the hash lives on the job row
        return self._insert("automation_call_logs", log)["id"]

    def save_onboarding_call_log(self, log: dict) -> str:
        return self._insert("automation_onboarding_call_logs", log)["id"]

    def save_review(self, review: dict) -> str:
        return self._insert("automation_call_reviews", review)["id"]


def open_store(settings, prefer: str | None = None):
    """CALLER_STORE=json|supabase|auto. auto -> Supabase when all six tables exist, else JSON."""
    choice = (prefer or settings.store or "auto").lower()
    if choice == "json":
        return JsonStore()
    if not (settings.supabase_url and settings.supabase_service_role_key):
        if choice == "supabase":
            raise RuntimeError("CALLER_STORE=supabase but SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY are missing")
        return JsonStore()
    store = SupabaseStore(settings.supabase_url, settings.supabase_service_role_key)
    missing = store.missing_tables()
    if missing:
        if choice == "supabase":
            raise RuntimeError(f"apply migrations first; missing tables: {', '.join(missing)}")
        return JsonStore()
    return store
