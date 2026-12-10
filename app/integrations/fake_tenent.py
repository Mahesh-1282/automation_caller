"""In-process stand-in for Tenent's /api/internal/caller/* endpoints.

Used by the tests and by `scripts/run_scheduler.py --fake-tenent`, so the whole
caller can run before the real endpoints exist. It enforces the same contract
the real Tenent must (docs/TENENT-CONTRACT.md): HMAC signature, 300 s clock
window, idempotency keys, room-type labels, consent required to onboard.
"""
from __future__ import annotations

import json
import uuid
from urllib.parse import urlsplit

import httpx

from app.integrations.tenent_client import PREFIX, verify

ROOM_LABELS = {"Single", "2 Sharing", "3 Sharing", "4 Sharing", "5+ Sharing", "Dormitory"}
AMENITIES = [
    {"key": "ac", "label": "AC"}, {"key": "wifi", "label": "Wi-Fi"}, {"key": "hot_water", "label": "Hot water"},
    {"key": "washing_machine", "label": "Washing machine"}, {"key": "power_backup", "label": "Power backup"},
    {"key": "cctv", "label": "CCTV"}, {"key": "warden", "label": "Warden"}, {"key": "parking", "label": "Parking"},
    {"key": "lift", "label": "Lift"}, {"key": "attached_bathroom", "label": "Attached bathroom"},
    {"key": "ro_water", "label": "RO drinking water"},
]


class FakeTenent:
    def __init__(self, secret: str, listings: list[dict] | None = None, leads: list[dict] | None = None):
        self.secret = secret
        self.listings = {x["listing_id"]: x for x in (listings or [])}
        self.leads = {x["lead_id"]: {**x, "status": x.get("status", "queued")} for x in (leads or [])}
        self.created: dict[str, dict] = {}
        self.opt_outs: list[dict] = []
        self.reviews: list[dict] = []
        self.lead_updates: list[dict] = []
        self.stock_writes: list[dict] = []
        self.alerts_fired: list[str] = []
        self.seen_keys: dict[str, dict] = {}
        self.rejected: list[str] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport(), base_url="https://tenent.test")

    # ------------------------------------------------------------------ dispatch
    def handle(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        target = url.path + (f"?{url.query}" if url.query else "")
        body = request.content
        if not verify(self.secret, request.headers.get("X-Caller-Timestamp", ""),
                      request.headers.get("X-Caller-Signature", ""), request.method, target, body):
            self.rejected.append(target)
            return httpx.Response(401, json={"error": "bad signature"})
        route = url.path.removeprefix(PREFIX)
        if request.method == "GET":
            limit = int(dict(p.split("=") for p in url.query.split("&") if p).get("limit", 50))
            if route == "/due-refresh":
                return httpx.Response(200, json=list(self.listings.values())[:limit])
            if route == "/due-onboarding":
                due = [{k: v for k, v in x.items() if k != "status"} for x in self.leads.values() if x["status"] == "queued"]
                return httpx.Response(200, json=due[:limit])
            if route == "/amenities":
                return httpx.Response(200, json=AMENITIES)
            return httpx.Response(404, json={"error": "not found"})

        payload = json.loads(body or b"{}")
        key = payload.get("idempotency_key")
        if not key:
            return httpx.Response(400, json={"error": "idempotency_key required"})
        if key in self.seen_keys:  # retry: same answer, applied once
            return httpx.Response(200, json=self.seen_keys[key])
        handler = {"/stock": self._stock, "/onboard": self._onboard, "/lead-status": self._lead_status,
                   "/opt-out": self._opt_out, "/review": self._review}.get(route)
        if not handler:
            return httpx.Response(404, json={"error": "not found"})
        status, out = handler(payload)
        if status == 200:
            self.seen_keys[key] = out
        return httpx.Response(status, json=out)

    # ------------------------------------------------------------------ handlers
    def _stock(self, p: dict):
        listing = self.listings.get(p["listing_id"])
        if not listing:
            return 404, {"error": "listing not found"}
        by_id = {v["variant_id"]: v for v in listing["variants"]}
        for v in p["variants"]:
            if v["variant_id"] not in by_id:
                return 400, {"error": f"unknown variant {v['variant_id']}"}
        for v in p["variants"]:
            old = by_id[v["variant_id"]]["stock_count"]
            by_id[v["variant_id"]]["stock_count"] = v["stock_count"]
            if old == 0 and v["stock_count"] > 0:
                self.alerts_fired.append(v["variant_id"])  # applyOwnerAction -> fireBedAlerts
        if p.get("confirm"):
            listing["last_confirmed_at"] = "now"
        self.stock_writes.append(p)
        return 200, {"ok": True, "listing_id": p["listing_id"], "last_confirmed_at": listing.get("last_confirmed_at")}

    def _onboard(self, p: dict):
        if not (p.get("consent") or {}).get("listing"):
            return 400, {"error": "listing consent required"}
        bad = [r["label"] for r in p.get("rooms", []) if r["label"] not in ROOM_LABELS]
        if bad or not p.get("rooms"):
            return 400, {"error": f"bad room labels {bad}"}
        lead = self.leads.get(p["lead_id"])
        if not lead:
            return 404, {"error": "lead not found"}
        listing_id, owner_id = str(uuid.uuid4()), str(uuid.uuid4())
        self.created[listing_id] = {**p, "status": "pending", "owner_id": owner_id}
        lead["status"] = "onboarded"
        return 200, {"ok": True, "listing_id": listing_id, "owner_id": owner_id,
                     "claim_url": f"https://t.me/TenentPartnerBot?start=claim_{uuid.uuid4().hex[:16]}"}

    def _lead_status(self, p: dict):
        lead = self.leads.get(p["lead_id"])
        if not lead:
            return 404, {"error": "lead not found"}
        lead["status"] = p["status"]
        self.lead_updates.append(p)
        return 200, {"ok": True}

    def _opt_out(self, p: dict):
        self.opt_outs.append(p)
        for lead in self.leads.values():
            if lead.get("_phone") == p["phone_e164"]:
                lead["status"] = "opted_out"
        return 200, {"ok": True}

    def _review(self, p: dict):
        self.reviews.append(p)
        return 200, {"ok": True}
