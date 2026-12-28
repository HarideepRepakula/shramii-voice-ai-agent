"""Real graph and database writes, mocked Groq structured responses."""
from unittest.mock import Mock

import pytest

from app.agents import details
from app.graph import build


@pytest.mark.parametrize("text,slot,expected", [
    ("9 pm to 11 pm", "09:00-11:00", False),
    ("9 to 11:30", "09:00-11:00", False),
    ("9 to 11 or 2 to 4", "09:00-11:00", False),
    ("11 am to 1 pm", "11:00-13:00", True),
    ("शाम ४ से ६", "16:00-18:00", True),
])
def test_explicit_window(text, slot, expected):
    assert details.matches_window(text, slot) is expected


def test_stop_suppresses_repeat_contact(session, send):
    send("Do not call me again")
    for message in ("Do not call me again", "1"):
        result = send(message)
        assert result["action"] == "blocked" and result["reply"] == ""
    assert session.mongo.human_handoffs.count_documents({}) == 1
    assert session.mongo.transcripts.count_documents({}) == 3


def test_reopened_booking_held(session, send):
    send("1")
    confirmed = send("warm fridge|Temple|09:00-11:00")
    assert confirmed["action"] == "confirmed"
    assert send("3")["stage"] == "reschedule"
    assert session.db.execute("""
        SELECT v.status,s.status,s.slot FROM visits v JOIN schedule s ON v.id=s.visit_id
        WHERE v.id=%s""", (confirmed["visit_id"],)).fetchone() == (
            "reserved", "reserved", "09:00-11:00")
    assert send("warm fridge|Temple|16:00-18:00")["action"] == "rescheduled"


def test_vague_correction_clears_previous_window(send):
    send("1")
    send("warm fridge||09:00-11:00")
    assert send("maybe after lunch")["details"]["preferred_slot"] is None
    assert send("|Temple|")["action"] == "partial"


@pytest.mark.parametrize("issue,landmark,window,language", [
    ("Fridge is warm", "Park", "9 to 11", "en"),
    ("फ्रिज बंद है", "मंदिर", "सुबह 9 से 11", "hi"),
])
def test_mocked_groq_turn(session, send, monkeypatch, issue, landmark, window, language):
    model = Mock()
    response = dict(intent="confirm", issue=issue, landmark=landmark, language=language,
                    preferred_slot="09:00-11:00", urgent=False, unclear=False)
    model.invoke.return_value = response
    monkeypatch.setattr(details, "chain", lambda: model)
    session.graph = build(session.db)
    send("1")
    text = f"{issue}, {landmark}, {window}"
    result = send(text)
    model.invoke.assert_called_once_with({"text": text, "choice": "confirm"})
    assert result["action"] == "confirmed"
    key = {"event_id": result["event_id"]}
    assert session.mongo.extracted_json.find_one(key)["details"] == response
    assert session.mongo.transcripts.find_one(key)["text"] == text
    assert session.mongo.decision_logs.find_one(key)["reason"] == result["reason"]
    assert session.db.execute("SELECT outcome,log_pending FROM call_responses WHERE event_id=%s",
                              (result["event_id"],)).fetchone() == ("confirmed", False)
