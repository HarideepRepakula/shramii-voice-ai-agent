from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import psycopg
from psycopg import sql
from pymongo.errors import AutoReconnect

from app.agents import decision
from app.simulate import offline
from app.storage import events
from db.seed import postgres, tomorrow
from db.seed import DATA


def test_ten_bookings(session, send):
    for c in DATA["customers"]:
        if c["technician"]:
            send("1", c["id"])
            result = send(f"{c['appliance']} broken | Park | {c['slot']}", c["id"])
            assert result["action"] == "confirmed"
    assert session.db.execute("SELECT count(*) FROM schedule WHERE status='confirmed'").fetchone()[0] == 10
    assert session.mongo.transcripts.count_documents({}) == 20


def test_cancel_refill_replay(session, send):
    first = send("2", event="repeat")
    assert first["action"] == "cancelled" and "C11" in first["promotion"]["reason"]
    assert send("2", event="repeat") == first
    assert session.db.execute("SELECT count(*) FROM schedule").fetchone()[0] == 10
    assert session.db.execute("SELECT count(*) FROM call_responses").fetchone()[0] == 1
    assert session.mongo.decision_logs.count_documents({}) == 1
    assert session.mongo.extracted_json.count_documents({}) == 0


def test_skip_ineligible(session, send):
    session.db.execute("UPDATE customers SET do_not_call=true WHERE id='C11'")
    assert "No eligible" in send("2")["promotion"]["reason"]
    assert session.db.execute("SELECT count(*) FROM schedule").fetchone()[0] == 9


def test_move_and_refill(session, send):
    send("3")
    result = send("fridge warm | Park | 16:00-18:00")
    assert result["action"] == "rescheduled"
    assert "T3" in result["reason"] and "C11" in result["promotion"]["reason"]
    assert session.db.execute("SELECT count(*) FROM schedule").fetchone()[0] == 11


def test_rollback(session, send, monkeypatch):
    send("3")
    before = session.db.execute("SELECT * FROM schedule ORDER BY visit_id").fetchall()
    monkeypatch.setattr(decision, "promote", Mock(side_effect=psycopg.OperationalError()))
    assert send("fridge warm | Park | 16:00-18:00")["action"] == "db_error"
    assert session.db.execute("SELECT * FROM schedule ORDER BY visit_id").fetchall() == before
    assert session.db.execute("SELECT count(*) FROM call_responses").fetchone()[0] == 1


def test_recover_mongo(session, send, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(events, "publish", Mock(side_effect=AutoReconnect()))
        assert send("2", event="recover")["pending"]
    assert session.retry_logs()
    assert not send("2", event="recover")["pending"]
    assert session.mongo.transcripts.count_documents({}) == 1
    assert session.db.execute("SELECT log_pending FROM call_responses").fetchall() == [(False,)]


def test_model_timeout(session, send):
    model = Mock(side_effect=TimeoutError())
    session.graph = events.build(session.db, model)
    send("1")
    assert send("free text")["action"] == "model_error"
    assert send("free text")["stage"] == "handoff"
    assert model.call_count == 2


def test_concurrent_requests(session, send):
    # Both washers need T2, the only eligible technician free at 16:00.
    barrier = Barrier(2)
    for customer in ("C2", "C4"):
        send("3", customer)

    def move(customer):
        with postgres.connect() as db:
            db.autocommit = True
            db.execute(sql.SQL("SET search_path TO {}").format(session.schema))
            service = events.Calls(db, session.mongo, offline)
            barrier.wait(timeout=10)
            return service.turn(f"{tomorrow()}-{customer}", str(uuid4()),
                                "washer leaks | Park | 16:00-18:00")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(move, ("C2", "C4")))
    assert sum(r["action"] == "rescheduled" for r in results) == 1
    assert sum(r["action"] == "conflict" for r in results) == 1
    assert session.db.execute("""SELECT count(*) FROM schedule
                                 WHERE technician_id='T2' AND slot='16:00-18:00'""").fetchone()[0] == 1
