"""Just-in-time phone lookup for onboarding leads.

Google Maps terms: name and phone may not be stored. So this fetches them right
before dialling, keeps them in memory for that one call, and returns them to the
caller. Nothing here writes the number to disk or to a log.

Billing: one Place Details request with a phone field = Enterprise SKU
(1,000 free a month). A local daily counter enforces PLACES_DAILY_CAP (30) on top
of the Cloud Console quota, so an overrun cannot happen even if the console cap is missing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx

from app.config import RUNTIME_DIR
from app.privacy import to_e164

FIELD_MASK = "nationalPhoneNumber,internationalPhoneNumber,displayName"
USAGE_FILE = RUNTIME_DIR / "places_usage.json"
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass
class PlaceContact:
    display_name: str
    phone_e164: str | None

    def __repr__(self) -> str:  # never print the number by accident
        return f"PlaceContact(display_name={self.display_name!r}, phone=<redacted>)"


class PlacesQuotaExceeded(RuntimeError):
    pass


class PlacesLookup:
    def __init__(self, api_key: str, daily_cap: int = 30, client: httpx.AsyncClient | None = None,
                 usage_file=USAGE_FILE):
        if not api_key:
            raise ValueError("GOOGLE_MAPS_API_KEY is not set")
        self.api_key = api_key
        self.daily_cap = daily_cap
        self._client = client
        self.usage_file = usage_file

    def _today(self) -> str:
        return datetime.now(IST).date().isoformat()

    def used_today(self) -> int:
        try:
            data = json.loads(self.usage_file.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return 0
        return int(data.get(self._today(), 0))

    def _count(self) -> None:
        self.usage_file.parent.mkdir(parents=True, exist_ok=True)
        self.usage_file.write_text(json.dumps({self._today(): self.used_today() + 1}))

    async def contact(self, place_id: str) -> PlaceContact:
        if self.used_today() >= self.daily_cap:
            raise PlacesQuotaExceeded(f"Place Details Enterprise daily cap {self.daily_cap} reached")
        client = self._client or httpx.AsyncClient()
        try:
            self._count()  # count before the request: a failed request may still be billed
            resp = await client.get(f"https://places.googleapis.com/v1/places/{place_id}",
                                    headers={"X-Goog-Api-Key": self.api_key, "X-Goog-FieldMask": FIELD_MASK},
                                    timeout=15)
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code >= 400:
            raise RuntimeError(f"Places HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        phone = data.get("internationalPhoneNumber") or data.get("nationalPhoneNumber") or ""
        return PlaceContact(display_name=(data.get("displayName") or {}).get("text", ""),
                            phone_e164=to_e164(phone))
