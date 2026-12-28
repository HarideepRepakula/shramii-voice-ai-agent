import os
from unittest.mock import Mock

import pytest

from app import rag
from app.graph import build


@pytest.mark.parametrize("question,source", [
    ("What are your hours?", "F1"), ("समय कैसे बदलें?", "F2"),
    ("Are parts included?", "F3"), ("जाँच का शुल्क कितना है?", "P1"),
    ("What is the AC cleaning fee?", "P2"), ("Washer cleaning price?", "P3"),
    ("फ्रिज की सफाई का कितना खर्च है?", "P4"),
])
def test_sources(question, source):
    assert rag.retrieve(question)[0]["id"] == source


@pytest.mark.parametrize("question", ["How much will the repair cost?", "Cleaning cost?",
                                      "Is there a warranty?", "Total repair cost including inspection?",
                                      "AC and washer cleaning price?"])
def test_unknown(question):
    assert not rag.retrieve(question)


def test_resume(session, send, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "mock")
    monkeypatch.setenv("GROQ_MODEL", "mock")
    generator = Mock(side_effect=lambda q, topic, quote: quote)
    monkeypatch.setattr(rag, "generate", generator)
    send("1")
    send("warm fridge|Temple|")
    result = send("What is the inspection fee?")
    assert result["stage"] == "confirm" and "299" in result["reply"]
    assert session.mongo.decision_logs.find_one({"event_id": result["event_id"]})["source_id"] == "P1"
    assert send("||09:00-11:00")["action"] == "confirmed"
    generator.assert_called_once()


@pytest.mark.parametrize("generator", [Mock(return_value="₹999"), Mock(side_effect=TimeoutError)])
def test_unsafe_answer(send, monkeypatch, generator):
    monkeypatch.setenv("GROQ_API_KEY", "mock")
    monkeypatch.setenv("GROQ_MODEL", "mock")
    monkeypatch.setattr(rag, "generate", generator)
    result = send("How much is AC cleaning?")
    assert result["stage"] == "handoff" and "999" not in result["reply"]
    generator.assert_called_once()


@pytest.mark.skipif(os.getenv("RUN_LIVE_GROQ") != "1", reason="Opt in to Groq")
@pytest.mark.parametrize("question,source", [("Are parts included?", "F3"),
                                              ("जाँच का शुल्क कितना है?", "P1")])
def test_live_answers(session, send, question, source):
    assert os.getenv("GROQ_MODEL") and os.getenv("GROQ_API_KEY")
    session.graph = build(session.db)
    result = send(question)
    assert result.get("source_id") == source and result["stage"] == "calling"
