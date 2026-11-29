"""Unit tests for the individual modules (one group per owner)."""
import datetime as dt

from fastapi.testclient import TestClient

from app.nlu import dates
from app.nlu.entities import EntityExtractor
from app.nlu.intent_classifier import IntentClassifier, rule_intent
from app.services.bookings import BookingStore
from app.services.faq import FaqRetriever
from app.services.slots import SlotService

TODAY = dt.date(2026, 12, 1)


# ---- intent classifier (member 1) ----
def test_intent_model_core_intents():
    clf = IntentClassifier().fit()
    for text, label in [("please cancel my booking", "cancel"), ("is there car parking", "faq"),
                        ("I'd like to arrange a specialist appointment", "book"),
                        ("let me talk to a human", "handoff")]:
        assert clf.predict(text).label == label


def test_intent_rules_for_yes_no():
    assert rule_intent("yes please").label == "affirm"
    assert rule_intent("no, hilltop instead").label == "deny"
    assert rule_intent("riverside") is None


def test_faq_retrieval_is_grounded():
    faq = FaqRetriever()
    entry, score = faq.search("where can I park")
    assert entry["id"] == "FAQ-06" and score > 0.25
    assert faq.search("tell me a joke")[0] is None


# ---- entity extraction (member 2) ----
def test_entities_normalise_surface_forms():
    ex = EntityExtractor()
    e = ex.extract("ref 2026 0003 for a bone doctor at lake view on 10 dec", TODAY)
    assert e["referral_code"] == "REF-2026-0003" and e["specialty"] == "orthopedics"
    assert e["location"] == "lakeview" and e["date"]["start"] == "2026-12-10"


def test_entities_typos_and_negation():
    ex = EntityExtractor()
    assert ex.extract("cardiolgy at hiltop", TODAY) .items() >= {"specialty": "cardiology", "location": "hilltop"}.items()
    assert ex.extract("not riverside, lakeview", TODAY)["location"] == "lakeview"
    assert "location" not in ex.extract("I want to book a specialist appointment", TODAY)


def test_date_parser_edges():
    assert dates.parse_date("next monday", TODAY).start == dt.date(2026, 12, 7)
    assert dates.parse_date("5 jan", TODAY).start == dt.date(2027, 1, 5)       # rolls into next year
    assert dates.parse_date("31 feb", TODAY).error == "invalid_date"
    assert dates.parse_date("today", TODAY).error == "same_day"
    assert dates.parse_date("earliest available", TODAY).flexible
    assert dates.parse_date("may I book an appointment", TODAY) is None
    assert dates.parse_exact_time("3 pm") == "15:00"


# ---- backend services (member 4) ----
def test_slots_are_deterministic_and_respect_rota():
    a = SlotService(BookingStore(":memory:")).find("cardiology", "riverside", dt.date(2026, 12, 2), 1)
    b = SlotService(BookingStore(":memory:")).find("cardiology", "riverside", dt.date(2026, 12, 2), 1)
    assert a == b and len(a) > 0
    svc = SlotService(BookingStore(":memory:"))
    assert svc.find("cardiology", "riverside", dt.date(2026, 12, 6), 1) == []      # Sunday
    assert svc.find("neurology", "lakeview", dt.date(2026, 12, 2), 14) == []       # not offered there


def test_api_chat_roundtrip(tmp_path, monkeypatch):
    from app.dialogue.manager import DialogueManager
    from app.interfaces import api
    monkeypatch.setattr(api, "_manager", DialogueManager(db_path=str(tmp_path / "api.db"), clock=lambda: TODAY))
    client = TestClient(api.app)
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/chat", json={"session_id": "api-1", "message": "REF-2026-0002 at Hilltop tomorrow"})
    body = r.json()
    assert r.status_code == 200 and body["stage"] == "offering" and body["slots"]["specialty"] == "dermatology"
    assert client.get("/session/api-1").json()["turn"] == 1
    assert client.post("/chat", json={"session_id": "bad id!", "message": "hi"}).status_code == 422
    assert client.post("/chat", json={"session_id": "api-1"}).status_code == 422       # missing field
    assert client.get("/session/nope").status_code == 404
