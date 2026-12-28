"""PowerShell entry point for a fictional text call."""
import argparse
import json
import os
from uuid import uuid4

import psycopg
from app.storage.mongo import local_client
from pymongo.errors import PyMongoError

from app.agents.calling import MENU
from app.agents.details import groq
from app.storage.events import Calls
from db.seed import DATA, postgres, tomorrow


def offline(text, choice):
    """Explicit offline fixture format, not a language model."""
    issue, landmark, slot = [part.strip() or None for part in text.split("|")]
    return dict(issue=issue, landmark=landmark, preferred_slot=slot, intent=choice,
                language="mixed", urgent=False, unclear=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("customer", choices=[c["id"] for c in DATA["customers"] if c["technician"]])
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    visit = f"{tomorrow()}-{args.customer}"
    if args.offline:
        print("Offline mock. Enter issue | landmark | HH:MM-HH:MM for details.")
    elif not all(os.getenv(k) for k in ("GROQ_MODEL", "GROQ_API_KEY")):
        print("Set GROQ_MODEL and GROQ_API_KEY or run with --offline.")
        return
    if os.environ["MONGO_DB"] != postgres.NAME:
        raise ValueError("Unexpected demo database")
    with postgres.connect() as db, local_client(3000) as client:
        db.autocommit = True
        calls = Calls(db, client[postgres.NAME], offline if args.offline else groq, offline=args.offline)
        if not calls.retry_logs():
            print("Some MongoDB logs remain queued for retry.")
        row = db.execute("""SELECT stage,do_not_call FROM visits v JOIN customers c ON c.id=v.customer_id
                            WHERE v.id=%s""", (visit,)).fetchone()
        if not row or row[1] or row[0] in ("cancelled", "handoff"):
            print("Visit unavailable for automated contact.")
            return
        print(MENU if row[0] == "calling" else "Resuming stage " + row[0])
        while True:
            text = input("Customer (blank for no answer, /exit to stop)> ")
            if text == "/exit":
                break
            state = calls.turn(visit, str(uuid4()), text)
            print(json.dumps(state, ensure_ascii=False, indent=2))
            if state.get("stage") in ("handoff", "cancelled") or state["action"] == "db_error":
                break


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, PyMongoError):
        print("Database unavailable. Check the local services and configuration.")
