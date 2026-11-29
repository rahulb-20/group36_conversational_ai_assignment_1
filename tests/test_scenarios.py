"""Scenario tests: the five use cases (T1-T5) plus negative / edge cases (T6-T12).

Each test states the expected behaviour in its docstring; scripts/run_transcripts.py
prints the actual conversations for the report.
"""
import pytest

from app.dialogue import state as S
from tests.conftest import say


def test_t1_happy_path_multi_turn_booking(dm):
    """UC1: information given over several turns is remembered and ends in a confirmed booking."""
    r = say(dm, "t1", "hi", "I need to book a specialist appointment")
    assert "referral code" in r.text.lower()
    r = say(dm, "t1", "REF-2026-0001")
    assert r.slots["specialty"] == "cardiology" and "location" in r.text.lower()
    r = say(dm, "t1", "Riverside")
    assert "date" in r.text.lower()
    r = say(dm, "t1", "tomorrow")
    assert r.stage == S.OFFERING and "1." in r.text
    r = say(dm, "t1", "2")
    assert r.stage == S.CONFIRMING
    r = say(dm, "t1", "yes")
    assert r.stage == S.BOOKED and r.booking_id.startswith("APT-")
    assert "Confirmation ID" in r.text
    booking = dm.bookings.get(r.booking_id)
    assert booking["referral_code"] == "REF-2026-0001" and booking["date"] == "2026-12-02"


def test_t2_one_shot_request_asks_only_for_missing_field(dm):
    """UC2: several slots in one utterance; the assistant asks only for what is missing."""
    r = say(dm, "t2", "Book dermatology at Hilltop with REF-2026-0002")
    assert r.slots["referral_code"] == "REF-2026-0002"
    assert r.slots["specialty"] == "dermatology" and r.slots["location"] == "hilltop"
    assert r.stage == S.COLLECTING and "date" in r.text.lower()
    assert "referral code" not in r.text.lower()
    r = say(dm, "t2", "earliest available")
    assert r.stage == S.OFFERING


def test_t3_user_correction_updates_state_and_offers(dm):
    """UC3: a correction after slots were offered replaces the value and triggers a new search."""
    r = say(dm, "t3", "REF-2026-0001", "Riverside", "tomorrow")
    assert r.stage == S.OFFERING and all(o_loc in r.text for o_loc in ["Riverside Clinic"])
    r = say(dm, "t3", "actually make it City Centre on Thursday instead")
    assert "Updated location: Riverside Clinic -> City Centre Hospital" in r.text
    assert r.slots["location"] == "city_centre" and r.slots["date"]["start"] == "2026-12-03"
    assert r.stage == S.OFFERING and "City Centre Hospital" in r.text and "Riverside Clinic, Dr." not in r.text
    r = say(dm, "t3", "the first one", "yes")
    assert r.stage == S.BOOKED and dm.bookings.get(r.booking_id)["location"] == "city_centre"


def test_t4_no_slots_offers_alternatives(dm):
    """UC4: specialty not offered at the preferred location -> explain and offer alternatives."""
    r = say(dm, "t4", "REF-2026-0004", "Lakeview", "tomorrow")
    assert "Neurology is not offered at Lakeview Clinic" in r.text
    assert r.stage == S.OFFERING and "City Centre Hospital" in r.text
    r = say(dm, "t4", "option 1")
    assert r.stage == S.CONFIRMING and r.slots["location"] == "city_centre"   # state follows the chosen alternative
    r = say(dm, "t4", "yes")
    assert r.stage == S.BOOKED


def test_t5_faq_interruption_then_reschedule_and_cancel(dm):
    """UC5: a question mid-flow is answered with a citation and the flow resumes; then reschedule and cancel."""
    r = say(dm, "t5", "REF-2026-0006", "what should I bring to the appointment?")
    assert "[FAQ-01]" in r.text and "location" in r.text.lower()        # answered, then re-asked
    assert r.slots["referral_code"] == "REF-2026-0006"                  # context kept
    r = say(dm, "t5", "Lakeview", "tomorrow morning", "1", "yes")
    first = r.booking_id
    assert r.stage == S.BOOKED
    r = say(dm, "t5", "I need to reschedule to Friday", "1", "yes")
    assert r.stage == S.BOOKED and r.booking_id != first
    assert dm.bookings.get(first)["status"] == "cancelled"
    assert dm.bookings.get(r.booking_id)["date"] == "2026-12-04"
    second = r.booking_id
    r = say(dm, "t5", "cancel my appointment")
    assert r.stage == S.CANCEL_CONFIRM
    r = say(dm, "t5", "yes")
    assert dm.bookings.get(second)["status"] == "cancelled" and r.booking_id is None


# ---- negative and edge cases ------------------------------------------------

def test_t6_invalid_referral_codes_then_handoff(dm):
    """Negative: malformed and unknown codes are rejected; three failures trigger a hand-off."""
    r = say(dm, "t6", "my code is REF-12")
    assert "not a valid referral code format" in r.text and r.slots["referral_code"] is None
    r = say(dm, "t6", "REF-2026-9999")
    assert "couldn't find referral REF-2026-9999" in r.text
    r = say(dm, "t6", "REF-2026-8888")
    assert "front desk" in r.text and r.slots["referral_code"] is None


def test_t7_expired_and_used_referrals_are_refused(dm):
    """Negative: expired / already-used referrals cannot be booked and the reason is explained."""
    r = say(dm, "t7", "REF-2026-0007")
    assert "expired on 2026-07-05" in r.text and r.slots["referral_code"] is None
    r = say(dm, "t7", "REF-2026-0008")
    assert "already been used" in r.text and r.slots["referral_code"] is None


def test_t8_invalid_dates_are_rejected(dm):
    """Edge: past, same-day, impossible and far-future dates are rejected with a reason."""
    say(dm, "t8", "REF-2026-0001", "Riverside")
    for text, expected in [("yesterday", "in the past"), ("today", "Same-day"), ("31 Feb", "valid calendar date"),
                           ("2027-12-25", "90 days")]:
        r = say(dm, "t8", text)
        assert expected in r.text and r.slots["date"] is None and r.stage == S.COLLECTING


def test_t9_specialty_mismatch_with_referral(dm):
    """Edge: the referral covers a different specialty than the one requested."""
    r = say(dm, "t9", "I want dermatology", "REF-2026-0001")
    assert "is for Cardiology, not Dermatology" in r.text and r.slots["specialty"] == "cardiology"
    r = say(dm, "t9", "change it to orthopedics")
    assert "only covers Cardiology" in r.text and r.slots["specialty"] == "cardiology"


def test_t10_out_of_scope_medical_and_gibberish(dm):
    """Negative: out-of-scope, medical-advice, emergency, empty and nonsense inputs never corrupt the state."""
    say(dm, "t10", "REF-2026-0001")
    assert "can only help" in say(dm, "t10", "what is the weather today").text
    assert "can't give medical advice" in say(dm, "t10", "what medicine should I take for my headache").text
    assert "emergency" in say(dm, "t10", "I have severe chest pain right now").text.lower()
    assert "didn't receive any text" in say(dm, "t10", "   ").text
    r = say(dm, "t10", "asdf qwer zxcv")
    assert "didn't understand" in r.text
    r = say(dm, "t10", "x" * 500)
    assert "too long" in r.text
    assert r.slots["referral_code"] == "REF-2026-0001" and r.slots["location"] is None


def test_t11_referral_cannot_be_booked_twice(dm):
    """Edge: a second session cannot reuse a referral that already has a confirmed booking."""
    r = say(dm, "t11a", "REF-2026-0010", "Riverside", "tomorrow", "1", "yes")
    assert r.stage == S.BOOKED
    r = say(dm, "t11b", "REF-2026-0010")
    assert "already been used" in r.text and r.booking_id is None
    slot_id = dm.bookings.get(say(dm, "t11a", "status").booking_id)["slot_id"]
    offers = dm.slots.find("cardiology", "riverside", dm.clock().replace(day=2), 1, limit=10)
    assert slot_id not in [o["slot_id"] for o in offers]            # the booked slot is no longer offered


def test_t12_state_survives_restart(dm, tmp_path):
    """Persistence: a new manager on the same database resumes the conversation."""
    from app.dialogue.manager import DialogueManager
    say(dm, "t12", "REF-2026-0003", "Riverside")
    dm2 = DialogueManager(db_path=str(tmp_path / "test.db"), clock=dm.clock)
    r = dm2.handle("t12", "thursday")
    assert r.slots["referral_code"] == "REF-2026-0003" and r.slots["location"] == "riverside"
    assert r.stage == S.OFFERING


def test_t13_statement_with_details_is_not_mistaken_for_a_question(dm):
    """Regression: 'I need a cardiologist, my referral is ...' resembles the FAQ 'do I need a referral'
    but must fill slots; a real question that contains a code validates the code."""
    r = say(dm, "t13", "I need a cardiologist, my referral is REF-2026-0001")
    assert r.slots["referral_code"] == "REF-2026-0001" and r.slots["specialty"] == "cardiology"
    assert "location" in r.text.lower()
    r = say(dm, "t13b", "is REF-2026-0007 still valid?")
    assert "expired" in r.text
    r = say(dm, "t13c", "do I need a referral to see a specialist?")
    assert "[FAQ-10]" in r.text


def test_t14_dont_mind_answers_apply_only_to_the_pending_slot(dm):
    """Edge: 'no preference' after the location question sets the location only, not the date."""
    r = say(dm, "t14", "REF-2026-0001", "no preference")
    assert r.slots["location"] == "any" and r.slots["date"] is None and "date" in r.text.lower()
    r = say(dm, "t14", "whatever")
    assert r.slots["date"]["flexible"] and r.stage == S.OFFERING


@pytest.mark.xfail(strict=True, reason="Known defect D-01: negated dates are read as the preferred date")
def test_t15_known_defect_negated_date(dm):
    """Unsuccessful scenario kept on purpose: 'I can't come on Friday' should NOT select Friday."""
    r = say(dm, "t15", "REF-2026-0001", "Riverside", "I can't come on Friday")
    assert r.slots["date"] is None
