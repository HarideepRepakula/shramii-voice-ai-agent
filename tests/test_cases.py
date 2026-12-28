"""Mandatory scenarios and graph paths. No external model calls."""
import pytest

from app.agents.calling import calling
from app.agents.decision import handoff
from db.seed import tomorrow

FULL = "washer leaks | Park | 09:00-11:00"


@pytest.mark.parametrize("inputs,customer,action,stage,contains", [
    (["7"], "C1", "wrong_key", "calling", "Press 1"),
    ([""], "C1", "no_answer", "handoff", ""),
    (["1", "Actually, I will not be home"], "C1", "unavailable", "unavailable", "2 to cancel"),
    (["1", "Come sometime after lunch, maybe"], "C1", "unclear", "confirm", "exact"),
    (["3", FULL], "C4", "full", "reschedule", "16:00-18:00"),
    (["1", "There is a burning smell"], "C1", "urgent", "handoff", "urgently"),
    (["How much will the repair cost?"], "C1", "question", "handoff", "verify"),
    (["Do not call me again"], "C1", "opt_out", "handoff", "won't call"),
])
def test_mandatory(session, send, inputs, customer, action, stage, contains):
    db = session.db
    before = db.execute("SELECT * FROM schedule ORDER BY visit_id").fetchall()
    for text in inputs:
        result = send(text, customer)
    assert result["action"] == action and result["stage"] == stage
    assert contains in result["reply"] and result["reason"] and not result["pending"]
    assert db.execute("SELECT * FROM schedule ORDER BY visit_id").fetchall() == before
    assert db.execute("SELECT count(*) FROM call_responses").fetchone()[0] == len(inputs)
    assert session.mongo.transcripts.count_documents({}) == len(inputs)
    assert session.mongo.decision_logs.count_documents({}) == len(inputs)
    assert session.mongo.human_handoffs.count_documents({}) == int(result["review"])
    if action == "no_answer":
        assert result["reply"] == ""
    if action == "urgent":
        assert session.mongo.extracted_json.find_one({})["details"]["urgent"]
    if action == "opt_out":
        assert db.execute("SELECT do_not_call FROM customers WHERE id='C1'").fetchone()[0]
        assert send("1")["action"] == "blocked"
    print(action, stage, result["reply"])


def test_unit_signals():
    assert calling({"text": "कॉल मत करें, जलने की गंध है"})["opt_out"]
    assert handoff({"action": "urgent", "reply": "Urgent"})["review"]


@pytest.mark.parametrize("first,second", [("7", "8"), ("1", "maybe"), ("3", "after lunch")])
def test_retry_limit(send, first, second):
    send(first)
    r = send(second)
    if first != "7":
        r = send(second)
    assert r["stage"] == "handoff"


def test_completed_then_changed(session, send):
    send("1")
    assert send("warm fridge | Temple | 09:00-11:00")["action"] == "confirmed"
    assert send("Actually, I will not be home")["review"]
    assert session.db.execute("SELECT status FROM schedule WHERE visit_id=%s",
                              (f"{tomorrow()}-C1",)).fetchone()[0] == "reserved"
    assert send("2")["action"] == "cancelled"


def test_partial_and_mixed(session, send):
    send("1")
    assert send("फ्रिज बंद है | Rose Park | ")["action"] == "partial"
    r = send(" | | 09:00-11:00")
    assert r["action"] == "confirmed"
    assert r["details"]["issue"] == "फ्रिज बंद है"
    assert session.mongo.extracted_json.find_one({"event_id": r["event_id"]})["details"] == r["details"]


def test_individual_fields(send):
    send("1")
    assert send("no cooling||")["action"] == "partial"
    assert send("|Park|")["action"] == "partial"
    assert send("||09:00-11:00")["action"] == "confirmed"


def test_conflicting_event_id(send):
    send("1", event="same")
    with pytest.raises(ValueError):
        send("2", event="same")


def test_full_then_accept_alternative(send):
    send("3", "C4")
    assert send(FULL, "C4")["action"] == "full"
    assert send("||16:00-18:00", "C4")["action"] == "rescheduled"
