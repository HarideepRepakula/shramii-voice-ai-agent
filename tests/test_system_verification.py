"""Cross-layer checks on private fixture databases."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from langsmith import Client, tracing_context

from app import rag
from app.graph import build
from app.simulate import offline


def test_full_catalogue(session, send):
    session.graph = build(session.db, offline, offline=True)
    for file in ("faq.json", "prices.json"):
        for row in json.loads((rag.DATA / file).read_text(encoding="utf8")):
            for language in ("en", "hi"):
                topic = row[language]
                if "inr" in row:
                    question = topic + (" price?" if language == "en" else " का शुल्क कितना है?")
                    expected = f"{topic} — ₹{row['inr']}"
                else:
                    question, expected = topic, row["answer_" + language]
                result = send(question)
                assert result.get("source_id") == row["id"], question
                assert result["reply"].startswith(expected)
                assert result["stage"] == "calling"


@pytest.mark.parametrize("question,source", [
    ("fridge safai kitne ki hai", "P4"), ("inspection kitna hai", "P1"),
    ("AC cleaning ka charge kitna hai?", "P2"), ("Parts included hain?", "F3"),
    ("AC cleaning and installation cost?", None),
    ("What is the cost of AC cleaning and gas refill?", None),
    ("Are parts included in warranty?", None),
    ("एसी सफाई और गैस का शुल्क कितना है?", None),
])
def test_scope(session, send, question, source):
    session.graph = build(session.db, offline, offline=True)
    result = send(question)
    assert result.get("source_id") == source
    if not source:
        assert result["review"] and result["stage"] == "handoff"
        assert "₹" not in result["reply"]


def test_daily_dispatch_and_event_parity(session, send):
    db = session.db
    assert db.execute("SELECT count(*) FROM customers").fetchone() == (14,)
    assert db.execute("SELECT count(*) FROM technicians").fetchone() == (3,)
    for text in ("१", "fridge warm | Temple | 09:00-11:00"):
        send(text)
    released = send("2", "C2")
    assert "No eligible" in released["promotion"]["reason"]
    send("burning smell", "C3")
    query = Path(__file__).parents[1] / "db/demo_queries.sql"
    rows = db.execute(query.read_text(encoding="utf8")).fetchall()
    assert len(rows) == len({row[:2] for row in rows}) == 9
    assert sum(row[-1] == "confirmed" for row in rows) == 1
    assert db.execute("""SELECT count(*) FROM schedule s JOIN technicians t ON t.id=s.technician_id
        JOIN visits v ON v.id=s.visit_id WHERE s.slot=ANY(t.slots)
        AND v.appliance=ANY(t.skills)""").fetchone() == (9,)
    records = db.execute("SELECT event_id, raw_response, pending_payload, log_pending FROM call_responses").fetchall()
    assert len(records) == 4
    for event, raw, payload, pending in records:
        key = {"event_id": event}
        assert not pending
        transcript = session.mongo.transcripts.find_one(key)
        assert transcript["text"] == raw and transcript["normalized_text"] == payload["normalized_text"]
        if raw == "१":
            assert transcript["normalized_text"] == "1"
        decision = session.mongo.decision_logs.find_one(key)
        for field in ("reason", "action", "stage"):
            assert decision[field] == payload[field]
        if payload["details"]:
            assert session.mongo.extracted_json.find_one(key)["details"] == payload["details"]
        assert session.mongo.human_handoffs.count_documents(key) == int(payload["review"])


def test_tracing_outage_does_not_repeat_booking(session, send, monkeypatch):
    failure = Mock(side_effect=TimeoutError("synthetic tracing failure"))
    monkeypatch.setattr(Client, "create_run", failure)
    monkeypatch.setattr(Client, "update_run", failure)
    with tracing_context(enabled=True, client=Client(api_key="fake", auto_batch_tracing=False)):
        result = send("2", event="once")
    assert failure.called and result["action"] == "cancelled"
    assert send("2", event="once") == result
    assert session.db.execute("SELECT count(*) FROM call_responses").fetchone() == (1,)
    assert session.mongo.decision_logs.count_documents({}) == 1
