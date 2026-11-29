"""Mock referral register lookup and validation."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Optional

from app import config
from app.services.bookings import BookingStore


@dataclass
class ReferralCheck:
    status: str                       # ok | not_found | expired | used | cancelled
    referral: Optional[dict] = None
    booking_id: Optional[str] = None  # the booking that already consumed this referral


class ReferralService:
    def __init__(self, bookings: BookingStore, path=None):
        path = path or (config.DATA_DIR / "referrals.json")
        rows = json.loads(open(path, encoding="utf-8").read())["referrals"]
        self.by_code = {r["code"]: r for r in rows}
        self.bookings = bookings

    def check(self, code: str, today: dt.date, ignore_booking: Optional[str] = None) -> ReferralCheck:
        """Validate a referral. ``ignore_booking`` lets a reschedule reuse its own referral."""
        ref = self.by_code.get(code)
        if ref is None:
            return ReferralCheck("not_found")
        if ref["status"] == "cancelled":
            return ReferralCheck("cancelled", ref)
        if ref["status"] == "used":
            return ReferralCheck("used", ref)
        if dt.date.fromisoformat(ref["expires"]) < today:
            return ReferralCheck("expired", ref)
        existing = self.bookings.active_for_referral(code)
        if existing and existing != ignore_booking:
            return ReferralCheck("used", ref, existing)
        return ReferralCheck("ok", ref)
