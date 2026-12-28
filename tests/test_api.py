from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from app import demo
from app.main import app
from db.seed import tomorrow


@pytest.fixture
def api(session):
    mongo = {key: session.mongo[key] for key in demo.COLLECTIONS}
    app.dependency_overrides[demo.dataset] = lambda: (session.db, mongo, uuid4())
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def turn(api, text, customer="C1", event=None):
    return api.post(f"/calls/{tomorrow()}-{customer}/turns",
                    json={"event_id": event or str(uuid4()), "text": text})


def test_read_api(api, session):
    assert api.get("/docs").status_code == 200
    health = api.get("/health").json()
    assert health["postgres"] and health["mongodb"]
    assert len(api.get("/customers").json()) == 14
    assert api.get("/customers/C1").json()["name"] == "Mira Rao"
    assert len(api.get("/schedule?available_only=true").json()) == 2
    stats = api.get("/stats").json()
    assert stats["reserved"] == session.db.execute("SELECT count(*) FROM schedule").fetchone()[0]
    assert stats["waiting"] == 4 and stats["technicians"] == 3
    assert api.get("/customers/C999").status_code == 404
    assert api.post("/calls/missing/start").status_code == 404
    assert turn(api, "1", "missing").status_code == 404
    assert turn(api, "1", event="bad").status_code == 422
    assert turn(api, "a"*1001).status_code == 422
    assert api.post("/demo/reset", json={"confirmation":"no"}).status_code == 422


def test_replay_and_refill(api):
    event = str(uuid4())
    first = turn(api, "2", event=event)
    assert first.status_code == 200
    assert turn(api, "2", event=event).json() == first.json()
    assert turn(api, "1", event=event).status_code == 409
    waiting = api.get("/waiting-list").json()
    assert waiting[0]["status"] == "promoted" and "C11" in waiting[0]["reason"]
    assert len(api.get("/logs").json()) == 1
    assert api.get("/stats").json()["cancelled"] == 1
    assert api.get("/schedule").json()[0]["customer"] == "Neha Gul"


def test_multi_turn(api, session):
    visit = f"{tomorrow()}-C1"
    assert "Press 1" in api.post(f"/calls/{visit}/start").json()["reply"]
    assert turn(api, "3").json()["stage"] == "reschedule"
    turn(api, "फ्रिज बंद है|Park|")
    assert turn(api, "Inspection fee?").json()["source_id"] == "P1"
    assert api.get("/rag", params={"q":"Inspection fee?"}).json()[0]["id"] == "P1"
    assert turn(api, "||16:00-18:00").json()["action"] == "rescheduled"
    logs = api.get("/logs", params={"visit_id":visit}).json()
    assert len(logs) == session.mongo.transcripts.count_documents({}) == 4
    assert logs[-1]["details"]["issue"] == "फ्रिज बंद है"
    assert logs[-2]["source_id"] == "P1"
    assert api.get("/stats").json()["rescheduled"] == 1
    assert api.get("/visits/" + visit).json()["technician_id"] == "T3"


@pytest.mark.parametrize("inputs,expected", [
    (["7"], "wrong_key"), ([""], "no_answer"),
    (["1", "Actually, I will not be home"], "unavailable"),
    (["1", "Come sometime after lunch, maybe"], "unclear"),
    (["3", "washer leaks|Park|09:00-11:00"], "full"),
    (["1","Burning smell"], "urgent"),
    (["How much will the repair cost?"], "question"),
    (["Do not call me again"], "opt_out"),
])
def test_mandatory_api(api, inputs, expected):
    for text in inputs:
        response = turn(api, text, "C4")
        assert response.status_code == 200
    assert response.json()["action"] == expected
    assert len(api.get("/logs").json()) == len(inputs)
    if expected in ("no_answer", "urgent", "question", "opt_out", "unavailable"):
        assert len(api.get("/handoffs").json()) == 1
    if expected == "opt_out":
        assert api.post(f"/calls/{tomorrow()}-C4/start").status_code == 409
        assert turn(api, "1", "C4").status_code == 409

def test_reset_isolated(api, session, monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def test_stores():
        yield session.db, session.mongo

    monkeypatch.setattr(demo, "stores", test_stores)
    with session.db.transaction(force_rollback=True):
        session.db.execute("UPDATE customers SET do_not_call=true WHERE id='C1'")
        response = api.post("/demo/reset", json={"confirmation": "RESET DEMO"})
        assert response.status_code == 200
        assert session.db.execute("SELECT count(*) FROM schedule").fetchone()[0] == 10
        assert not session.db.execute("SELECT do_not_call FROM customers WHERE id='C1'").fetchone()[0]
        from psycopg import sql
        session.db.execute(sql.SQL("SET search_path TO {}").format(session.schema))
        assert session.db.execute("SELECT do_not_call FROM customers WHERE id='C1'").fetchone()[0]




def test_dashboard_evidence(api):
    turn(api, "1")
    turn(api, "fridge warm | Park | 09:00-11:00")
    logs = api.get("/logs").json()
    assert logs[0]["route"] == ["calling", "decision"]
    assert logs[1]["route"] == ["calling", "details_agent", "decision"]
    assert logs[1]["trace_id"] is None
    assert any(s["issue"] == "fridge warm" for s in api.get("/schedule").json())
    turn(api, "Inspection fee?", "C2")
    assert api.get("/logs").json()[-1]["route"] == ["calling", "knowledge", "decision"]
