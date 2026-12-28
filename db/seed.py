"""Run from the project root with python -m db.seed."""
import json
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from app.storage import mongo, postgres

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA = json.loads((ROOT / "data/seed.json").read_text(encoding="utf8"))


def tomorrow():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date() + timedelta(days=1)


def seed(conn, day):
    conn.execute((ROOT / "db/schema.sql").read_text(encoding="utf8"))
    for tech in DATA["technicians"]:
        conn.execute("""INSERT INTO technicians VALUES (%(id)s,%(name)s,%(skills)s,%(slots)s)
                        ON CONFLICT (id) DO NOTHING""", tech)
    position = 0
    for customer in DATA["customers"]:
        conn.execute("""INSERT INTO customers(id,name,mock_phone,address)
                        VALUES (%(id)s,%(name)s,%(phone)s,%(address)s)
                        ON CONFLICT (id) DO NOTHING""", customer)
        cid = customer["id"]
        key = f"{day}-{cid}"
        values = (key, cid, day, customer["appliance"])
        if customer["technician"]:
            created = conn.execute("""INSERT INTO visits(id,customer_id,service_date,appliance)
                                      VALUES (%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING
                                      RETURNING id""", values).fetchone()
            # A rerun must never recreate a cancelled reservation.
            if created:
                conn.execute("""INSERT INTO schedule(visit_id,technician_id,service_date,slot)
                                VALUES (%s,%s,%s,%s)""",
                             (key, customer["technician"], day, customer["slot"]))
        else:
            position += 1
            conn.execute("""INSERT INTO waiting_list
                            (id,customer_id,service_date,appliance,preferred_slot,queue_position)
                            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
                         (*values, customer["slot"], position))
    print(day, "visits, reservations/confirmations, wait entries:",
          conn.execute("""SELECT (SELECT count(*) FROM visits WHERE service_date=%s),
                          (SELECT count(*) FROM schedule WHERE service_date=%s),
                          (SELECT count(*) FROM waiting_list WHERE service_date=%s)""",
                       (day, day, day)).fetchone())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--postgres-only", action="store_true")
    group.add_argument("--mongo-only", action="store_true")
    args = parser.parse_args()
    if not args.postgres_only:
        mongo.initialize()
    if not args.mongo_only:
        with postgres.connect() as connection:
            seed(connection, tomorrow())
