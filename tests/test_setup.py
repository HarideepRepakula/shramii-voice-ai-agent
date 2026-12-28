import json

import psycopg
import pytest

from db.seed import DATA, ROOT, seed, tomorrow
from app.storage.postgres import connect


def test_fixtures():
    techs = {t["id"]: t for t in DATA["technicians"]}
    customers = DATA["customers"]
    assert len(techs) == len(DATA["technicians"]) == 3 and len(customers) == 14
    assert sum(len(t["slots"]) for t in techs.values()) == 12
    assert len({c["id"] for c in customers}) == 14
    assert len({c["phone"] for c in customers}) == 14
    booked = [c for c in customers if c["technician"]]
    assert len(booked) == 10
    assert len({(c["technician"], c["slot"]) for c in booked}) == 10
    for c in booked:
        tech = techs[c["technician"]]
        assert c["slot"] in tech["slots"] and c["appliance"] in tech["skills"]


def test_knowledge():
    for name in ("faq", "prices"):
        rows = json.loads((ROOT / f"data/{name}.json").read_text(encoding="utf8"))
        assert len({r["id"] for r in rows}) == len(rows) > 0
        assert all(r["en"] and r["hi"] for r in rows)
        if name == "prices":
            assert all(r["inr"] > 0 for r in rows)


def test_examples():
    lines = (ROOT / "data/examples.jsonl").read_text(encoding="utf8").splitlines()
    outputs = [json.loads(line)["output"] for line in lines]
    assert len(outputs) == 10
    for lang in ("en", "hi"):
        assert sum(o["language"] == lang for o in outputs) == 5
    for output in outputs:
        assert set(output) == {"intent", "issue", "landmark", "preferred_slot",
                               "urgent", "unclear", "language"}


def test_postgres():
    day = tomorrow()
    with connect() as conn, conn.transaction(force_rollback=True):
        seed(conn, day)
        seed(conn, day)
        for table, count in [("customers",14), ("technicians",3), ("visits",10),
                             ("schedule",10), ("waiting_list",4)]:
            condition = "" if table in ("customers","technicians") else " WHERE service_date=%s"
            args = () if not condition else (day,)
            assert conn.execute(f"SELECT count(*) FROM {table}" + condition, args).fetchone()[0] == count
        assert conn.execute("""SELECT count(*) FROM schedule s JOIN technicians t
                            ON s.technician_id=t.id JOIN visits v ON v.id=s.visit_id
                            WHERE s.service_date=%s AND s.slot=ANY(t.slots)
                            AND v.appliance=ANY(t.skills)""", (day,)).fetchone()[0] == 10
        with pytest.raises(psycopg.errors.UniqueViolation):
            with conn.transaction():
                conn.execute("""UPDATE schedule SET technician_id='T1'
                                WHERE visit_id=%s""", (f"{day}-C2",))


def test_mongo():
    import os
    from uuid import uuid4
    from pymongo import MongoClient
    from pymongo.errors import DuplicateKeyError
    from app.storage.mongo import initialize, COLLECTIONS

    initialize()
    initialize()
    with MongoClient(os.environ["MONGO_URI"]) as client:
        db = client["shramii_phase1"]
        for name, field in COLLECTIONS.items():
            key = str(uuid4())
            doc = {"event_id": key, "visit_id": "mock-test", field: {} if field == "details" else "demo"}
            result = db[name].insert_one(doc)
            try:
                assert db[name].find_one({"event_id": key}) == doc
                with pytest.raises(DuplicateKeyError):
                    db[name].insert_one({k:v for k,v in doc.items() if k != "_id"})
            finally:
                db[name].delete_one({"_id": result.inserted_id})
