"""Simulated specialist slot schedule.

Slots are generated from the weekly rota in data/clinics.json. Whether a slot is
"already taken by someone else" is decided by a hash of its id, so availability
is pseudo-random but identical on every machine and every run (no RNG state).
Bookings made through the assistant are subtracted on top.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Iterable, List, Optional

from app import config
from app.nlu.dates import bucket
from app.services.bookings import BookingStore


class SlotService:
    def __init__(self, bookings: BookingStore, path=None):
        path = path or (config.DATA_DIR / "clinics.json")
        data = json.loads(open(path, encoding="utf-8").read())
        self.specialties = data["specialties"]
        self.locations = data["locations"]
        self.schedules = data["schedules"]
        self.slot_minutes = data["slot_minutes"]
        self.occupancy = data["occupancy_percent"]
        self.bookings = bookings

    # ---- directory helpers ----------------------------------------------
    def specialty_label(self, key: str) -> str:
        return self.specialties[key]["label"]

    def location_label(self, key: str) -> str:
        return "any location" if key == "any" else self.locations[key]["label"]

    def locations_for(self, specialty: str) -> List[str]:
        seen = []
        for s in self.schedules:
            if s["specialty"] == specialty and s["location"] not in seen:
                seen.append(s["location"])
        return seen

    # ---- slot generation ------------------------------------------------
    def _externally_taken(self, slot_id: str) -> bool:
        digest = hashlib.sha256(slot_id.encode("utf-8")).hexdigest()
        return int(digest[:8], 16) % 100 < self.occupancy

    def _day_slots(self, sched: dict, day: dt.date) -> Iterable[dict]:
        if day.weekday() not in sched["weekdays"]:
            return
        start = dt.datetime.combine(day, dt.time.fromisoformat(sched["start"]))
        end = dt.datetime.combine(day, dt.time.fromisoformat(sched["end"]))
        step = dt.timedelta(minutes=self.slot_minutes)
        cur = start
        while cur < end:
            time = cur.strftime("%H:%M")
            slot_id = "%s-%s-%s-%s" % (self.locations[sched["location"]]["code"], sched["specialty"][:4].upper(),
                                       day.isoformat(), time.replace(":", ""))
            yield {"slot_id": slot_id, "doctor": sched["doctor"], "specialty": sched["specialty"],
                   "location": sched["location"], "date": day.isoformat(), "time": time}
            cur += step

    def find(self, specialty: str, location: Optional[str], start: dt.date, days: int = 1,
             time_pref: Optional[str] = None, limit: int = 3, exclude: Optional[set] = None) -> List[dict]:
        """Free slots for a specialty, earliest first. ``location`` None/'any' searches everywhere."""
        exclude = exclude or set()
        booked = self.bookings.taken_slot_ids()
        found: List[dict] = []
        for offset in range(days):
            day = start + dt.timedelta(days=offset)
            todays: List[dict] = []
            for sched in self.schedules:
                if sched["specialty"] != specialty:
                    continue
                if location not in (None, "any") and sched["location"] != location:
                    continue
                for slot in self._day_slots(sched, day):
                    if slot["slot_id"] in exclude or slot["slot_id"] in booked:
                        continue
                    if self._externally_taken(slot["slot_id"]):
                        continue
                    if time_pref and bucket(slot["time"]) != time_pref:
                        continue
                    todays.append(slot)
            found.extend(sorted(todays, key=lambda s: (s["time"], s["location"])))
            if len(found) >= limit:
                break
        return found[:limit]

    def is_free(self, slot: dict) -> bool:
        return slot["slot_id"] not in self.bookings.taken_slot_ids() and not self._externally_taken(slot["slot_id"])

    def alternatives(self, specialty: str, location: str, start: dt.date, days: int,
                     time_pref: Optional[str], exclude: Optional[set] = None) -> dict:
        """Called when the exact request has no free slot. Relaxes one constraint at a time
        and reports which one was relaxed so the reply can explain it."""
        exclude = exclude or set()
        offered_here = location in ("any", None) or location in self.locations_for(specialty)
        options: List[dict] = []
        reasons: List[str] = []

        def add(slots: List[dict], reason: str, cap: int):
            added = 0
            for s in slots:
                if len(options) >= 3 or added >= cap:
                    break
                if s["slot_id"] not in {o["slot_id"] for o in options}:
                    options.append(s)
                    added += 1
            if added and reason not in reasons:
                reasons.append(reason)

        if not offered_here:
            add(self.find(specialty, "any", start, days, time_pref, 3, exclude), "other_location", 3)
            add(self.find(specialty, "any", start, config.FLEXIBLE_WINDOW_DAYS, None, 3, exclude),
                "other_location_date", 3)
            return {"offered_here": False, "options": options, "reasons": reasons}

        if time_pref:      # 1. same place and day, any time of day
            add(self.find(specialty, location, start, days, None, 3, exclude), "other_time", 1)
        # 2. same place, nearest later dates
        later = start + dt.timedelta(days=days)
        add(self.find(specialty, location, later, config.FLEXIBLE_WINDOW_DAYS, time_pref, 3, exclude), "other_date", 2)
        # 3. other locations on the requested date(s)
        if location not in ("any", None):
            others = [s for s in self.find(specialty, "any", start, days, time_pref, 6, exclude)
                      if s["location"] != location]
            add(others, "other_location", 2)
        if len(options) < 3:   # 4. last resort: anywhere, any time, next two weeks
            add(self.find(specialty, "any", start, config.FLEXIBLE_WINDOW_DAYS, None, 6, exclude), "other_date", 3)
        return {"offered_here": True, "options": options, "reasons": reasons}
