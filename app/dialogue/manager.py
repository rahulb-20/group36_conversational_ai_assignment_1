"""Dialogue manager: the policy that turns (state, intent, entities) into the next action.

It is a frame-based (slot-filling) manager layered on a small finite-state machine:

    COLLECTING -> OFFERING -> CONFIRMING -> BOOKED
         ^            |            |           |
         +------------+------------+-----------+   (corrections, reschedule, cancel)

Each turn:  preprocess -> NLU (intent + entities) -> global commands -> stage rules
            -> slot updates and validation -> next best action -> template response.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from app import config
from app.dialogue.state import (BOOKED, CANCEL_CONFIRM, COLLECTING, CONFIRMING, ENDED, OFFERING,
                                DialogueState, empty_slots)
from app.dialogue.store import SessionStore
from app.nlg import templates as T
from app.nlu.entities import EntityExtractor
from app.nlu.intent_classifier import IntentClassifier
from app.nlu.preprocess import normalise
from app.services.bookings import BookingError, BookingStore
from app.services.faq import FaqRetriever
from app.services.referrals import ReferralService
from app.services.slots import SlotService

EMERGENCY_RE = re.compile(r"\b(emergency|can not breathe|difficulty breathing|severe chest pain|heart attack|"
                          r"unconscious|having a stroke|heavy bleeding|bleeding heavily|suicid\w*)\b")
STRONG = ("referral_code", "referral_code_invalid", "specialty", "location", "choice")
ANSWER_OVERRIDE = 0.60     # below this confidence, an utterance carrying task entities is an answer
COMMAND_THRESHOLD = 0.50   # state-changing commands need at least this confidence
INFO_LABELS = ("faq", "out_of_scope", "greet", "help", "medical_advice", "status")
COMMANDS = ("goodbye", "restart", "handoff", "cancel", "reschedule")
QUESTION_RE = re.compile(r"^(do|does|is|are|which|where|what|how|when|why|can i|could i|should i|will)\b")
TASK_ENTITIES = STRONG + ("specialty_unsupported", "date", "date_error", "time_pref")


@dataclass
class Reply:
    text: str
    stage: str
    slots: Dict[str, object]
    intent: str
    confidence: float
    entities: Dict[str, object] = field(default_factory=dict)
    trace: List[str] = field(default_factory=list)   # policy decisions, shown in --debug mode
    booking_id: Optional[str] = None


class DialogueManager:
    def __init__(self, db_path: str = config.DB_PATH, clock: Callable[[], dt.date] = config.today):
        self.clock = clock
        self.bookings = BookingStore(db_path)
        self.store = SessionStore(db_path)
        self.referrals = ReferralService(self.bookings)
        self.slots = SlotService(self.bookings)
        self.faq = FaqRetriever()
        self.extractor = EntityExtractor()
        self.classifier = IntentClassifier().fit()
        self.nlg = T.Nlg(self.slots)

    # ------------------------------------------------------------------ #
    # public entry point
    # ------------------------------------------------------------------ #
    def handle(self, session_id: str, text: str) -> Reply:
        state = self.store.load(session_id) or DialogueState(session_id)
        if state.stage == ENDED:                       # a new message after goodbye starts afresh
            state = DialogueState(session_id)
        today = self.clock()
        trace: List[str] = []
        raw = text if isinstance(text, str) else ""

        if not raw.strip():
            trace.append("guard:empty_input")
            return self._finish(state, raw, T.EMPTY + " " + self._next_step(state, today, trace),
                                "empty", 0.0, {}, trace)
        if len(raw) > config.MAX_MESSAGE_CHARS:
            return self._finish(state, raw[:60] + "...", T.TOO_LONG, "too_long", 0.0, {},
                                trace + ["guard:too_long"])

        clean = normalise(raw)
        ents = self.extractor.extract(clean, today, expected=state.pending_slot,
                                      offering=state.stage == OFFERING)
        intent = self.classifier.predict(clean)
        label = self._resolve_label(intent, ents, state, clean, trace)

        out = self._policy(state, clean, label, intent.confidence, ents, today, trace)
        return self._finish(state, raw, out, label, intent.confidence, ents, trace)

    def _resolve_label(self, intent, ents: dict, state: DialogueState, clean: str, trace: List[str]) -> str:
        """Combine the classifier output with context. Thresholds are asymmetric on purpose:
        the costlier a wrong guess, the more confidence the model needs."""
        label, conf = intent.label, intent.confidence
        if intent.source == "rule":
            return label
        fallback_label = "inform" if ents else "unknown"
        if "referral_code" in ents and label in INFO_LABELS:
            # A well-formed referral code is the strongest task signal there is: validate it
            # rather than answer around it ("is REF-2026-0001 still valid?").
            trace.append("nlu:referral_code_present(%s %.2f)->inform" % (label, conf))
            return "inform"
        if label == "faq":
            is_question = bool(QUESTION_RE.match(clean)) or clean.endswith("?")
            if is_question and conf >= 0.20:
                return label                   # a question stays a question even if it names a clinic
            if ents:                           # a statement carrying task details is not a question
                trace.append("nlu:statement_with_entities(faq %.2f)->inform" % conf)
                return "inform"
        if conf < config.INTENT_THRESHOLD:
            trace.append("nlu:low_confidence(%s %.2f)->%s" % (label, conf, fallback_label))
            return fallback_label
        if label in COMMANDS and conf < COMMAND_THRESHOLD:
            # goodbye / restart / cancel / reschedule / handoff change or end the task: never on a weak guess
            trace.append("nlu:command_needs_confidence(%s %.2f)->%s" % (label, conf, fallback_label))
            return fallback_label
        if (conf < ANSWER_OVERRIDE and label not in ("book", "reschedule", "cancel", "more_options")
                and (ents or self._answers_prompt(state.pending_slot, ents))):
            # Context beats a lukewarm classifier: "today" right after "What date?" is an answer,
            # even though the model has only seen "today" in out-of-scope examples.
            trace.append("nlu:task_entities(%s %.2f)->inform" % (label, conf))
            return "inform"
        return label

    @staticmethod
    def _answers_prompt(pending: Optional[str], ents: dict) -> bool:
        """True when the utterance contains a value (valid or not) for the slot just asked for."""
        related = {"referral_code": ("referral_code", "referral_code_invalid"),
                   "specialty": ("specialty", "specialty_unsupported"),
                   "location": ("location",), "date": ("date", "date_error")}
        return any(k in ents for k in related.get(pending or "", ()))

    def reset(self, session_id: str) -> None:
        self.store.delete(session_id)

    # ------------------------------------------------------------------ #
    # policy
    # ------------------------------------------------------------------ #
    def _policy(self, state: DialogueState, clean: str, label: str, conf: float, ents: dict,
                today: dt.date, trace: List[str]) -> str:
        nlg = self.nlg
        strong = any(k in ents for k in STRONG)
        has_task_ents = any(k in ents for k in TASK_ENTITIES)
        notes: List[str] = []

        # 1. safety and global commands -----------------------------------
        if EMERGENCY_RE.search(clean):
            trace.append("policy:emergency")
            return T.EMERGENCY
        if label == "goodbye":
            trace.append("policy:goodbye")
            state.stage = ENDED
            if state.booking_id:
                return "%s Your appointment %s stays confirmed." % (T.GOODBYE, state.booking_id)
            return T.GOODBYE
        if label == "restart":
            trace.append("policy:restart")
            self._clear(state)
            return "Okay, I've cleared everything. " + self._next_step(state, today, trace)
        if label == "handoff":
            trace.append("policy:handoff")
            return self._handoff(state)
        if label == "help":
            trace.append("policy:help")
            return T.HELP + "\n" + self._next_step(state, today, trace)
        if label == "medical_advice" and not strong:
            trace.append("policy:refuse_medical_advice")
            return T.MEDICAL + " " + self._next_step(state, today, trace)
        if label == "status":
            trace.append("policy:status")
            return nlg.summary(state) + "\n" + self._next_step(state, today, trace)

        # 2. cancellation -------------------------------------------------
        if state.stage == CANCEL_CONFIRM:
            if label == "affirm":
                trace.append("policy:cancel_confirmed")
                old = state.booking_id
                self.bookings.cancel(old)
                state.booking_id, state.selected, state.offered = None, None, []
                state.slots["date"], state.slots["time_pref"] = None, None
                state.stage, state.pending_slot = COLLECTING, None
                return ("Appointment %s is cancelled and the slot has been released. Your referral %s can be "
                        "used again - say 'book' to schedule a new slot, or 'bye' to finish."
                        % (old, state.slots["referral_code"]))
            if label == "deny":
                trace.append("policy:cancel_aborted")
                state.stage = BOOKED
                return "No problem - appointment %s is unchanged." % state.booking_id
            return "Please answer yes or no: do you want to cancel appointment %s?" % state.booking_id
        if label == "cancel":
            if state.booking_id:
                trace.append("policy:ask_cancel_confirmation")
                state.stage = CANCEL_CONFIRM
                return ("Do you want to cancel appointment %s (%s)? (yes/no)"
                        % (state.booking_id, nlg.slot_line(state.selected)))
            trace.append("policy:discard_request")
            self._clear(state)
            return "There is no confirmed appointment, so I've discarded the request in progress. " \
                   + self._next_step(state, today, trace)

        # 3. reschedule (falls through so "reschedule to Friday" works in one turn)
        if label == "reschedule":
            if state.booking_id:
                trace.append("policy:reschedule_start")
                state.reschedule_of, state.booking_id = state.booking_id, None
                state.slots["date"], state.slots["time_pref"] = None, None
                state.offered, state.selected, state.seen_slot_ids = [], None, []
                state.stage = COLLECTING
                notes.append("Okay, let's reschedule %s. It stays booked until you confirm a new slot."
                             % state.reschedule_of)
            elif not state.reschedule_of:
                notes.append("You don't have a confirmed appointment to reschedule yet.")

        # 4. questions and out-of-scope -------------------------------------
        if label == "faq":
            entry, score = self.faq.search(clean)
            trace.append("policy:faq(score=%.2f)" % score)
            if entry:
                return "%s [%s]\n%s" % (entry["answer"], entry["id"], self._next_step(state, today, trace))
            if not has_task_ents:
                return self._fallback(state, today, trace)
        if label == "out_of_scope" and not strong:
            trace.append("policy:out_of_scope")
            return T.OUT_OF_SCOPE + " " + self._next_step(state, today, trace)

        # 5. stage-specific handling --------------------------------------
        if state.stage == CONFIRMING and not has_task_ents:
            if label == "affirm":
                return self._book(state, today, trace)
            if label in ("deny", "more_options"):
                trace.append("policy:selection_rejected")
                state.selected, state.stage = None, OFFERING
                if label == "more_options":
                    return self._more_options(state, today, trace)
                return "Okay, not booked. " + nlg.offer(state.offered)
        if state.stage == OFFERING:
            picked = self._pick(state, ents)
            if picked == "out_of_range":
                return "Please choose a number between 1 and %d.\n%s" % (len(state.offered),
                                                                         nlg.options(state.offered))
            if picked is None and label == "affirm" and len(state.offered) == 1:
                picked = state.offered[0]
            if picked is not None:
                trace.append("policy:slot_selected")
                state.selected, state.stage = picked, CONFIRMING
                state.slots["location"] = picked["location"]       # an alternative may differ from the request
                d = dt.date.fromisoformat(picked["date"])
                state.slots["date"] = {"start": picked["date"], "days": 1, "flexible": False,
                                       "label": d.strftime("%a %d %b %Y")}
                return nlg.confirm(picked, state)
            if label in ("more_options", "deny") and not has_task_ents:
                return self._more_options(state, today, trace)
            if label == "affirm" and not has_task_ents:
                return "Which option would you like?\n" + nlg.options(state.offered)
        if state.stage == BOOKED and (has_task_ents or label == "book"):
            trace.append("policy:already_booked")
            return ("You already have a confirmed appointment (%s). Say 'reschedule' to change it "
                    "or 'cancel' to cancel it." % state.booking_id)

        # 6. slot filling: apply and validate what the user told us --------
        changed, blocked = self._apply_entities(state, ents, today, notes, trace)
        if blocked:
            return " ".join(notes)
        if changed and state.stage in (OFFERING, CONFIRMING):
            trace.append("policy:correction_invalidates_offer")
            state.offered, state.selected, state.seen_slot_ids = [], None, []
            state.stage = COLLECTING

        if not changed and not notes:
            if label == "greet":
                trace.append("policy:greet")
                return T.WELCOME + "\n" + self._next_step(state, today, trace)
            if label == "book":
                trace.append("policy:start_booking")
                return "Sure, let's get that booked. " + self._next_step(state, today, trace)
            if label == "deny":
                return "Okay. " + self._next_step(state, today, trace)
            if label == "affirm" and state.stage == COLLECTING:
                return self._next_step(state, today, trace)
            if label == "more_options" and state.stage == OFFERING:
                return self._more_options(state, today, trace)
            if has_task_ents:                       # user repeated a value we already hold
                trace.append("policy:no_change")
                return "I already have that noted. " + self._next_step(state, today, trace)
            return self._fallback(state, today, trace)

        nxt = self._next_step(state, today, trace)
        return (" ".join(notes) + ("\n" if notes else "") + nxt).strip()

    # ------------------------------------------------------------------ #
    # slot updates and validation
    # ------------------------------------------------------------------ #
    def _apply_entities(self, state: DialogueState, ents: dict, today: dt.date, notes: List[str],
                        trace: List[str]) -> Tuple[bool, bool]:
        """Returns (state_changed, blocked). ``blocked`` means the reply is final (hand-off)."""
        s, svc = state.slots, self.slots
        changed = False

        # referral first: it decides which specialty is allowed
        if "referral_code" in ents:
            code = ents["referral_code"]
            if code != s["referral_code"]:
                check = self.referrals.check(code, today, ignore_booking=state.reschedule_of)
                trace.append("validate:referral=%s" % check.status)
                if check.status == "ok":
                    ref_spec = check.referral["specialty"]
                    if s["referral_code"]:
                        notes.append("Updated referral: %s -> %s." % (s["referral_code"], code))
                    wanted = ents.get("specialty") or s["specialty"]
                    if wanted and wanted != ref_spec:
                        notes.append("Referral %s is for %s, not %s, so I'll book %s. A %s visit needs its own "
                                     "referral." % (code, svc.specialty_label(ref_spec), svc.specialty_label(wanted),
                                                    svc.specialty_label(ref_spec), svc.specialty_label(wanted)))
                    else:
                        notes.append("Referral %s is valid for %s (expires %s)."
                                     % (code, svc.specialty_label(ref_spec), check.referral["expires"]))
                    s["referral_code"], s["specialty"], state.referral = code, ref_spec, check.referral
                    state.invalid_referral_attempts = 0
                    changed = True
                else:
                    if self._referral_problem(state, code, check, notes):
                        return changed, True
        elif "referral_code_invalid" in ents:
            trace.append("validate:referral=malformed")
            state.invalid_referral_attempts += 1
            notes.append("'%s' is not a valid referral code format. Codes look like REF-2026-0001 "
                         "(REF, 4-digit year, 4-digit number)." % ents["referral_code_invalid"])
            if self._too_many_attempts(state, notes):
                return changed, True

        if "specialty" in ents:
            spec = ents["specialty"]
            if state.referral and spec != state.referral["specialty"]:
                if "referral_code" not in ents:      # mismatch already explained above otherwise
                    trace.append("validate:specialty_mismatch")
                    notes.append("Your referral %s only covers %s, so I can't book %s with it."
                                 % (s["referral_code"], svc.specialty_label(state.referral["specialty"]),
                                    svc.specialty_label(spec)))
            elif spec != s["specialty"]:
                if s["specialty"]:
                    notes.append("Updated specialty: %s -> %s."
                                 % (svc.specialty_label(s["specialty"]), svc.specialty_label(spec)))
                s["specialty"] = spec
                changed = True
        elif "specialty_unsupported" in ents:
            trace.append("validate:specialty_unsupported")
            names = ", ".join(v["label"] for v in svc.specialties.values())
            notes.append("Sorry, '%s' isn't available through this service. I can book: %s."
                         % (ents["specialty_unsupported"], names))

        if "location" in ents and ents["location"] != s["location"]:
            if s["location"]:
                notes.append("Updated location: %s -> %s."
                             % (svc.location_label(s["location"]), svc.location_label(ents["location"])))
            s["location"] = ents["location"]
            changed = True

        if "date_error" in ents:
            trace.append("validate:date=%s" % ents["date_error"]["code"])
            notes.append(self.nlg.date_error(ents["date_error"]))
        elif "date" in ents:
            new, old = ents["date"], s["date"]
            if not old or (old["start"], old["days"]) != (new["start"], new["days"]):
                if old:
                    notes.append("Updated date: %s -> %s." % (old["label"], new["label"]))
                s["date"] = new
                changed = True

        if "time_pref" in ents and ents["time_pref"] != s["time_pref"]:
            if s["time_pref"]:
                notes.append("Updated time of day: %s -> %s." % (s["time_pref"], ents["time_pref"]))
            s["time_pref"] = ents["time_pref"]
            changed = True
        if changed:
            trace.append("state:slots_updated")
        return changed, False

    def _referral_problem(self, state: DialogueState, code: str, check, notes: List[str]) -> bool:
        state.invalid_referral_attempts += 1
        if check.status == "not_found":
            notes.append("I couldn't find referral %s in the register. Please check the code on your "
                         "referral letter." % code)
        elif check.status == "expired":
            notes.append("Referral %s expired on %s and can't be used. Please ask your referring doctor for a "
                         "new one [FAQ-04], or give me a different code." % (code, check.referral["expires"]))
        elif check.status == "used":
            extra = " (booking %s)" % check.booking_id if check.booking_id else ""
            notes.append("Referral %s has already been used for an appointment%s. Each referral covers one "
                         "first appointment [FAQ-03]." % (code, extra))
        else:
            notes.append("Referral %s was cancelled by the referring doctor and can't be used." % code)
        if self._too_many_attempts(state, notes):
            return True
        notes.append("(attempt %d of %d)" % (state.invalid_referral_attempts, config.MAX_REFERRAL_ATTEMPTS))
        return False

    def _too_many_attempts(self, state: DialogueState, notes: List[str]) -> bool:
        if state.invalid_referral_attempts >= config.MAX_REFERRAL_ATTEMPTS:
            state.invalid_referral_attempts = 0
            notes.append("I couldn't verify a referral after %d attempts. %s"
                         % (config.MAX_REFERRAL_ATTEMPTS, self._handoff(state)))
            return True
        return False

    # ------------------------------------------------------------------ #
    # actions
    # ------------------------------------------------------------------ #
    def _next_step(self, state: DialogueState, today: dt.date, trace: List[str]) -> str:
        """Next best action given the state: ask for a missing slot, (re)show offers, or search."""
        if state.stage == BOOKED:
            state.pending_slot = None
            return "Is there anything else I can help with?"
        if state.stage == CONFIRMING and state.selected:
            return self.nlg.confirm(state.selected, state)
        if state.stage == OFFERING and state.offered:
            return self.nlg.offer(state.offered)
        d = state.slots.get("date")
        if d and dt.date.fromisoformat(d["start"]) <= today:      # stale date from an old session
            state.slots["date"] = None
        missing = state.missing()
        if missing:
            state.stage, state.pending_slot = COLLECTING, missing[0]
            trace.append("action:ask(%s)" % missing[0])
            return self.nlg.ask(missing[0], state)
        state.pending_slot = None
        return self._search(state, today, trace)

    def _search(self, state: DialogueState, today: dt.date, trace: List[str]) -> str:
        s, svc = state.slots, self.slots
        start, days = dt.date.fromisoformat(s["date"]["start"]), s["date"]["days"]
        head = "Looking for %s at %s, %s%s." % (
            svc.specialty_label(s["specialty"]), svc.location_label(s["location"]), s["date"]["label"],
            (", " + s["time_pref"]) if s["time_pref"] else "")
        found = svc.find(s["specialty"], s["location"], start, days, s["time_pref"])
        if found:
            trace.append("action:offer(%d)" % len(found))
            self._set_offer(state, found)
            return head + "\n" + self.nlg.offer(found)
        alt = svc.alternatives(s["specialty"], s["location"], start, days, s["time_pref"])
        if alt["options"]:
            trace.append("action:offer_alternatives(%s)" % ",".join(alt["reasons"]))
            self._set_offer(state, alt["options"])
            return self.nlg.offer_alternatives(state, alt)
        trace.append("action:no_availability")
        state.slots["date"], state.stage, state.pending_slot = None, COLLECTING, "date"
        return self.nlg.nothing_available(state)

    @staticmethod
    def _set_offer(state: DialogueState, offered: List[dict]) -> None:
        state.offered, state.selected, state.stage = offered, None, OFFERING
        state.seen_slot_ids = list(dict.fromkeys(state.seen_slot_ids + [o["slot_id"] for o in offered]))

    def _more_options(self, state: DialogueState, today: dt.date, trace: List[str]) -> str:
        s, svc = state.slots, self.slots
        start, days = dt.date.fromisoformat(s["date"]["start"]), s["date"]["days"]
        seen = set(state.seen_slot_ids)
        more = svc.find(s["specialty"], s["location"], start, days, s["time_pref"], exclude=seen)
        if not more:
            more = svc.alternatives(s["specialty"], s["location"], start, days, s["time_pref"], exclude=seen)["options"]
        if not more:
            trace.append("action:no_more_options")
            return ("I have no further slots for that request. Please give me a different date or location.\n"
                    + self.nlg.options(state.offered))
        trace.append("action:offer_more(%d)" % len(more))
        self._set_offer(state, more)
        return "Here are some other slots:\n%s\nReply with the option number, or say 'more options'." \
               % self.nlg.options(more)

    @staticmethod
    def _pick(state: DialogueState, ents: dict):
        """Resolve 'option 2' / 'the last one' / '10:30' against the offers on screen."""
        if "choice" in ents:
            n = ents["choice"]
            if n == -1:
                return state.offered[-1]
            if 1 <= n <= len(state.offered):
                return state.offered[n - 1]
            return "out_of_range"
        if "exact_time" in ents and not any(k in ents for k in ("date", "location", "specialty")):
            hits = [o for o in state.offered if o["time"] == ents["exact_time"]]
            if len(hits) == 1:
                return hits[0]
        return None

    def _book(self, state: DialogueState, today: dt.date, trace: List[str]) -> str:
        slot, code = state.selected, state.slots["referral_code"]
        check = self.referrals.check(code, today, ignore_booking=state.reschedule_of)
        if check.status != "ok":                       # re-validate right before committing
            trace.append("action:book_failed(referral_%s)" % check.status)
            state.slots["referral_code"], state.referral = None, None
            state.stage, state.selected, state.offered = COLLECTING, None, []
            return "Referral %s can no longer be used (%s). %s" % (code, check.status,
                                                                 self._next_step(state, today, trace))
        try:
            if not self.slots.is_free(slot):
                raise BookingError("slot_taken")
            replaced = None
            if state.reschedule_of:
                self.bookings.cancel(state.reschedule_of)
                replaced = state.reschedule_of
            booking_id = self.bookings.create(state.session_id, code, slot)
        except BookingError as exc:
            trace.append("action:book_failed(%s)" % exc)
            state.stage, state.selected, state.offered = COLLECTING, None, []
            return "Sorry, that slot was just taken by someone else. " + self._search(state, today, trace)
        trace.append("action:booked(%s)" % booking_id)
        state.booking_id, state.reschedule_of = booking_id, None
        state.stage, state.offered, state.pending_slot = BOOKED, [], None
        return self.nlg.booked(booking_id, slot, state, replaced)

    def _handoff(self, state: DialogueState) -> str:
        have = any(v for v in state.slots.values())
        summary = ("\nDetails to quote - " + self.nlg.summary(state)[len("So far I have - "):]) if have else ""
        return T.HANDOFF.format(session=state.session_id, summary=summary)

    def _fallback(self, state: DialogueState, today: dt.date, trace: List[str]) -> str:
        state.fallback_count += 1
        trace.append("policy:fallback(%d)" % state.fallback_count)
        nxt = self._next_step(state, today, trace)
        if state.fallback_count == 1:
            return "Sorry, I didn't understand that. " + nxt
        if state.fallback_count == 2:
            return "I still didn't get that. You can say 'help' to see what I can do.\n" + nxt
        return ("I'm having trouble understanding. Say 'human' for the front desk, 'start over' to reset, "
                "or answer this:\n" + nxt)

    @staticmethod
    def _clear(state: DialogueState) -> None:
        """Reset the task but keep the session id, turn counter and history."""
        state.stage, state.slots, state.referral = COLLECTING, empty_slots(), None
        state.pending_slot, state.offered, state.seen_slot_ids, state.selected = None, [], [], None
        state.booking_id, state.reschedule_of, state.invalid_referral_attempts = None, None, 0

    def _finish(self, state: DialogueState, user_text: str, out: str, label: str, conf: float,
                ents: dict, trace: List[str]) -> Reply:
        if not any(t.startswith("policy:fallback") for t in trace):
            state.fallback_count = 0
        state.turn += 1
        state.history.append({"turn": state.turn, "user": user_text, "assistant": out, "intent": label,
                              "confidence": round(conf, 3), "stage": state.stage})
        state.history = state.history[-50:]
        self.store.save(state)
        return Reply(text=out, stage=state.stage, slots=dict(state.slots), intent=label,
                     confidence=round(conf, 3), entities=ents, trace=trace, booking_id=state.booking_id)
