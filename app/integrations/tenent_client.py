"""HTTP client for Tenent's /api/internal/caller/* endpoints.

Python never writes listing stock itself: Tenent's Astro code
(applyOwnerAction -> tryRebuild + fireBedAlerts) owns the snapshot and the
student alerts, so every change goes through these endpoints.

Authentication (exactly what Tenent must verify, see docs/TENENT-CONTRACT.md):
    X-Caller-Timestamp: unix seconds
    X-Caller-Signature: hex(HMAC_SHA256(CALLER_SHARED_SECRET,
                            timestamp + "\\n" + METHOD + "\\n" + path_with_query + "\\n" + raw_body))
    path_with_query is the request target as sent, e.g. "/api/internal/caller/due-refresh?limit=50".
    raw_body is the exact bytes sent ("" for GET). Requests more than 300 s off are rejected.

Every POST carries an idempotency_key (the call log id) so a retry never applies twice.
Retries: network errors, 429 and 5xx, with exponential backoff. 4xx is final.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import httpx

MAX_SKEW_SEC = 300
PREFIX = "/api/internal/caller"


def canonical(ts: str, method: str, path: str, body: bytes) -> bytes:
    return f"{ts}\n{method.upper()}\n{path}\n".encode() + body


def sign(secret: str, ts: str, method: str, path: str, body: bytes) -> str:
    return hmac.new(secret.encode(), canonical(ts, method, path, body), hashlib.sha256).hexdigest()


def verify(secret: str, ts: str, signature: str, method: str, path: str, body: bytes,
           now: float | None = None) -> bool:
    """Reference verifier (the fake Tenent in tests uses it; Tenent's TS must match it)."""
    try:
        if abs((now or time.time()) - int(ts)) > MAX_SKEW_SEC:
            return False
    except ValueError:
        return False
    return hmac.compare_digest(sign(secret, ts, method, path, body), signature or "")


def encode_body(payload: dict) -> bytes:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()


class TenentError(RuntimeError):
    def __init__(self, status: int | None, message: str):
        super().__init__(f"Tenent {status}: {message}")
        self.status = status


class TenentClient:
    def __init__(self, base_url: str, secret: str, client: httpx.AsyncClient | None = None,
                 retries: int = 3, backoff: float = 0.5, timeout: float = 20.0):
        if not secret:
            raise ValueError("CALLER_SHARED_SECRET is not set (see .env.example)")
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self._client = client
        self.retries = retries
        self.backoff = backoff
        self.timeout = timeout

    @classmethod
    def from_settings(cls, settings, client: httpx.AsyncClient | None = None) -> "TenentClient":
        return cls(settings.tenent_base_url, settings.caller_shared_secret, client=client)

    async def _request(self, method: str, path: str, params: dict | None = None, payload: dict | None = None):
        target = PREFIX + path + (f"?{urlencode(params)}" if params else "")
        body = encode_body(payload) if payload is not None else b""
        client = self._client or httpx.AsyncClient()
        last: Exception | None = None
        try:
            for attempt in range(self.retries + 1):
                ts = str(int(time.time()))
                headers = {"X-Caller-Timestamp": ts, "X-Caller-Signature": sign(self.secret, ts, method, target, body)}
                if payload is not None:
                    headers["Content-Type"] = "application/json"
                try:
                    resp = await client.request(method, self.base_url + target, content=body, headers=headers,
                                                timeout=self.timeout)
                except httpx.HTTPError as exc:
                    last = TenentError(None, f"{type(exc).__name__}: {exc}")
                else:
                    if resp.status_code < 400:
                        return resp.json() if resp.content else {}
                    last = TenentError(resp.status_code, resp.text[:300])
                    if resp.status_code != 429 and resp.status_code < 500:
                        raise last
                if attempt < self.retries:
                    await asyncio.sleep(self.backoff * (2 ** attempt))
            raise last  # type: ignore[misc]
        finally:
            if self._client is None:
                await client.aclose()

    # ---- reads
    async def due_refresh(self, limit: int = 50) -> list[dict]:
        return await self._request("GET", "/due-refresh", {"limit": limit})

    async def due_onboarding(self, limit: int = 30) -> list[dict]:
        return await self._request("GET", "/due-onboarding", {"limit": limit})

    async def amenities(self) -> list[dict]:
        """[{key, label}] from the hostel category form_schema (the bot uses the same list)."""
        return await self._request("GET", "/amenities")

    # ---- writes (all idempotent)
    async def post_stock(self, *, idempotency_key: str, listing_id: str, call_log_id: str,
                         variants: list[dict], confirm: bool = True) -> dict:
        return await self._request("POST", "/stock", payload={
            "idempotency_key": idempotency_key, "listing_id": listing_id, "call_log_id": call_log_id,
            "variants": variants, "confirm": confirm})

    async def post_onboard(self, payload: dict) -> dict:
        if not payload.get("idempotency_key"):
            raise ValueError("onboard payload needs idempotency_key")
        return await self._request("POST", "/onboard", payload=payload)

    async def post_lead_status(self, *, idempotency_key: str, lead_id: str, status: str,
                               next_call_at: str | None = None, note: str | None = None,
                               referred_phone: str | None = None) -> dict:
        body = {"idempotency_key": idempotency_key, "lead_id": lead_id, "status": status}
        body.update({k: v for k, v in (("next_call_at", next_call_at), ("note", note),
                                       ("referred_phone", referred_phone)) if v})
        return await self._request("POST", "/lead-status", payload=body)

    async def post_opt_out(self, *, idempotency_key: str, phone_e164: str, reason: str, source: str = "call") -> dict:
        return await self._request("POST", "/opt-out", payload={
            "idempotency_key": idempotency_key, "phone_e164": phone_e164, "source": source, "reason": reason})

    async def post_review(self, *, idempotency_key: str, call_log_id: str, listing_id: str,
                          proposed_changes: dict, flag_reasons: list[str]) -> dict:
        return await self._request("POST", "/review", payload={
            "idempotency_key": idempotency_key, "call_log_id": call_log_id, "listing_id": listing_id,
            "proposed_changes": proposed_changes, "flag_reasons": flag_reasons})
