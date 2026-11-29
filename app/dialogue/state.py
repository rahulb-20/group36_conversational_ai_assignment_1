"""Dialogue state: everything the assistant remembers about one conversation."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

# Stages of the task (a small finite-state machine)
COLLECTING = "collecting"          # still gathering referral / specialty / location / date
OFFERING = "offering"              # slot options are on screen
CONFIRMING = "confirming"          # one slot chosen, waiting for yes/no
BOOKED = "booked"                  # appointment confirmed
CANCEL_CONFIRM = "cancel_confirm"  # asked "really cancel?"
ENDED = "ended"

REQUIRED_SLOTS = ("referral_code", "specialty", "location", "date")


def empty_slots() -> Dict[str, object]:
    return {"referral_code": None, "specialty": None, "location": None, "date": None, "time_pref": None}


@dataclass
class DialogueState:
    session_id: str
    stage: str = COLLECTING
    slots: Dict[str, object] = field(default_factory=empty_slots)
    referral: Optional[dict] = None            # validated referral record
    pending_slot: Optional[str] = None         # the slot the last prompt asked for
    offered: List[dict] = field(default_factory=list)
    seen_slot_ids: List[str] = field(default_factory=list)   # so "more options" never repeats
    selected: Optional[dict] = None
    booking_id: Optional[str] = None
    reschedule_of: Optional[str] = None
    invalid_referral_attempts: int = 0
    fallback_count: int = 0
    turn: int = 0
    history: List[dict] = field(default_factory=list)

    def missing(self) -> List[str]:
        return [s for s in REQUIRED_SLOTS if self.slots.get(s) is None]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DialogueState":
        return cls(**data)
