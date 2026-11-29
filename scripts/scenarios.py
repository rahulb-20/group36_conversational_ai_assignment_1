"""Scripted conversations shared by the transcript generator and the evaluation script.

``check`` receives (final_reply, dialogue_manager) and returns True when the scenario's
success criterion from the report (D1 use-case table / D4 test table) is met.
"""
from __future__ import annotations

SCENARIOS = [
    {"id": "UC1", "title": "Step-by-step booking (context carried across turns)",
     "turns": ["hi", "I need to book a specialist appointment", "REF-2026-0001", "Riverside", "tomorrow", "2", "yes"],
     "check": lambda r, dm: r.stage == "booked" and dm.bookings.get(r.booking_id)["date"] == "2026-12-02"},
    {"id": "UC2", "title": "One-shot request; assistant asks only for the missing date",
     "turns": ["Book dermatology at Hilltop with REF-2026-0002", "earliest available", "the first one", "yes please"],
     "check": lambda r, dm: r.stage == "booked" and dm.bookings.get(r.booking_id)["location"] == "hilltop"},
    {"id": "UC3", "title": "User correction after options were offered",
     "turns": ["REF-2026-0010", "Riverside", "tomorrow", "actually make it City Centre on Thursday instead",
               "the first one", "yes"],
     "check": lambda r, dm: r.stage == "booked" and dm.bookings.get(r.booking_id)["location"] == "city_centre"
     and dm.bookings.get(r.booking_id)["date"] == "2026-12-03"},
    {"id": "UC4", "title": "No slots for the request; alternatives offered and accepted",
     "turns": ["I have referral REF-2026-0004 and I'd like Lakeview tomorrow", "option 1", "yes"],
     "check": lambda r, dm: r.stage == "booked" and dm.bookings.get(r.booking_id)["specialty"] == "neurology"},
    {"id": "UC5", "title": "Clinic question mid-flow, then reschedule and cancel",
     "turns": ["REF-2026-0006", "what should I bring to the appointment?", "Lakeview", "tomorrow morning", "1", "yes",
               "I need to reschedule to Friday", "1", "yes", "cancel my appointment", "yes", "bye"],
     "check": lambda r, dm: r.stage == "ended" and [b["status"] for b in dm.bookings.all()
                                                     if b["referral_code"] == "REF-2026-0006"] == ["cancelled"] * 2},
    {"id": "N1", "title": "Negative: malformed, unknown and expired referral codes, then hand-off",
     "turns": ["my code is REF-12", "REF-2026-9999", "REF-2026-0007"],
     "check": lambda r, dm: "front desk" in r.text and r.slots["referral_code"] is None and not dm.bookings.all()},
    {"id": "N2", "title": "Negative: invalid dates, out-of-scope, medical advice and nonsense input",
     "turns": ["REF-2026-0003", "Riverside", "yesterday", "31 Feb", "today", "what is the weather today",
               "what medicine should I take for my headache", "asdf qwer zxcv", ""],
     "check": lambda r, dm: r.stage == "collecting" and r.slots["date"] is None
     and r.slots["location"] == "riverside" and not dm.bookings.all()},
    {"id": "N3", "title": "Edge: referral covers a different specialty; unsupported specialty",
     "turns": ["I want to see a dermatologist", "REF-2026-0001", "change it to orthopedics", "I need an oncologist"],
     "check": lambda r, dm: r.slots["specialty"] == "cardiology" and "isn't available" in r.text},
]
