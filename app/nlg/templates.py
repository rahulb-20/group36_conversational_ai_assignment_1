"""Template-based response generation. Every sentence the assistant can say lives here,
so wording is auditable and nothing is hallucinated."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from app.services.slots import SlotService

WELCOME = ("Hello! I'm the specialist referral scheduling assistant (demo with synthetic data). "
           "I can book, reschedule or cancel a specialist appointment using your referral code.")
HELP = ("Here is what I can do:\n"
        "  - book a specialist appointment: I need your referral code, specialty, preferred location and date\n"
        "  - show other slots ('more options'), change any detail ('actually Hilltop instead')\n"
        "  - reschedule or cancel a confirmed appointment\n"
        "  - answer clinic questions (what to bring, parking, opening hours, fees)\n"
        "Say 'start over' to reset or 'human' to get front-desk contact details.")
EMERGENCY = ("This assistant cannot help in an emergency. If this is urgent, call your local emergency "
             "number (112 in India) or go to the nearest emergency department now.")
MEDICAL = ("I'm sorry, I can't give medical advice or interpret results - I can only help with scheduling. "
           "Please raise this with your doctor during the appointment.")
OUT_OF_SCOPE = "I can only help with specialist referral appointments and clinic information."
EMPTY = "I didn't receive any text. Please type your message."
TOO_LONG = "That message is too long for me to process. Please send a shorter message (under 400 characters)."
HANDOFF = ("I'll hand this over to the front desk. Please call the mock helpline 000-555-0100 "
           "(Mon-Sat 09:00-18:00) and quote your session id {session}.{summary}")
GOODBYE = "Thank you. Goodbye!"


def _date(iso: str) -> str:
    return dt.date.fromisoformat(iso).strftime("%a %d %b %Y")


class Nlg:
    def __init__(self, slots: SlotService):
        self.svc = slots

    # ---- prompts for missing information --------------------------------
    def ask(self, slot: str, state) -> str:
        if slot == "referral_code":
            return "What is your referral code? It looks like REF-2026-0001."
        if slot == "specialty":
            names = ", ".join(v["label"] for v in self.svc.specialties.values())
            return "Which specialty were you referred to? (%s)" % names
        if slot == "location":
            spec = state.slots.get("specialty")
            if spec:
                locs = " or ".join(self.svc.location_label(l) for l in self.svc.locations_for(spec))
                return ("Which location do you prefer? %s is available at %s. You can also say 'any'."
                        % (self.svc.specialty_label(spec), locs))
            return "Which location do you prefer? (Riverside, Hilltop, City Centre, Lakeview, or 'any')"
        if slot == "date":
            return ("What date would you like? For example 'tomorrow', 'next Monday', '12 Dec' "
                    "or 'earliest available'.")
        return "How can I help?"

    # ---- slot presentation ----------------------------------------------
    def slot_line(self, s: dict) -> str:
        return "%s at %s - %s, %s (%s)" % (_date(s["date"]), s["time"], self.svc.location_label(s["location"]),
                                           s["doctor"], self.svc.specialty_label(s["specialty"]))

    def options(self, offered: List[dict]) -> str:
        return "\n".join("  %d. %s" % (i + 1, self.slot_line(s)) for i, s in enumerate(offered))

    def offer(self, offered: List[dict]) -> str:
        return ("I found these available slots:\n%s\nReply with the option number, or say 'more options'."
                % self.options(offered))

    def offer_alternatives(self, state, alt: dict) -> str:
        spec = self.svc.specialty_label(state.slots["specialty"])
        loc = self.svc.location_label(state.slots["location"])
        when = state.slots["date"]["label"]
        if not alt["offered_here"]:
            where = " or ".join(self.svc.location_label(l) for l in self.svc.locations_for(state.slots["specialty"]))
            head = "%s is not offered at %s; it runs at %s." % (spec, loc, where)
        else:
            pref = (" in the %s" % state.slots["time_pref"]) if state.slots.get("time_pref") else ""
            head = "There are no free %s slots at %s for %s%s." % (spec, loc, when, pref)
            d = state.slots["date"]
            if d["days"] == 1 and dt.date.fromisoformat(d["start"]).weekday() == 6:
                head = "All locations are closed on Sundays [FAQ-07], so nothing is available on %s." % when
        return ("%s Here are the closest alternatives:\n%s\nReply with the option number, "
                "or give me a different date or location." % (head, self.options(alt["options"])))

    def nothing_available(self, state) -> str:
        return ("I couldn't find any free %s slots in the next few weeks for that request. "
                "Please try a different date or location, or say 'human' for the front desk."
                % self.svc.specialty_label(state.slots["specialty"]))

    def confirm(self, slot: dict, state) -> str:
        return ("You chose: %s.\nReferral: %s. Shall I confirm this booking? (yes/no)"
                % (self.slot_line(slot), state.slots["referral_code"]))

    def booked(self, booking_id: str, slot: dict, state, replaced: Optional[str]) -> str:
        head = "Your appointment is confirmed."
        if replaced:
            head = "Your appointment has been rescheduled (previous booking %s cancelled)." % replaced
        return ("%s\n  Confirmation ID: %s\n  %s\n  Address: %s\n  Referral: %s\n"
                "What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and "
                "previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change."
                % (head, booking_id, self.slot_line(slot), self.svc.locations[slot["location"]]["address"],
                   state.slots["referral_code"]))

    def summary(self, state) -> str:
        s = state.slots
        parts = [
            "referral: %s" % (s["referral_code"] or "not given"),
            "specialty: %s" % (self.svc.specialty_label(s["specialty"]) if s["specialty"] else "not given"),
            "location: %s" % (self.svc.location_label(s["location"]) if s["location"] else "not given"),
            "date: %s" % (s["date"]["label"] if s["date"] else "not given"),
        ]
        if s.get("time_pref"):
            parts.append("time of day: %s" % s["time_pref"])
        text = "So far I have - " + "; ".join(parts) + "."
        if state.booking_id and state.selected:
            text += "\nConfirmed appointment %s: %s." % (state.booking_id, self.slot_line(state.selected))
        return text

    # ---- validation messages --------------------------------------------
    @staticmethod
    def date_error(err: dict) -> str:
        return {
            "past_date": "%s is in the past." % err["label"],
            "same_day": "Same-day appointments can't be booked here; the earliest is the next working day [FAQ-08].",
            "too_far": "%s is more than 90 days away; I can only book up to 90 days ahead." % err["label"],
            "invalid_date": "That doesn't look like a valid calendar date.",
        }[err["code"]]
