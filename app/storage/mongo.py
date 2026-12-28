"""Separate event collections linked by visit and event IDs."""
import os
from urllib.parse import urlsplit

from pymongo import MongoClient

COLLECTIONS = {
    "transcripts": "text",
    "extracted_json": "details",
    "decision_logs": "reason",
    "human_handoffs": "reason",
}


def local_client(timeout):
    uri = os.environ["MONGO_URI"]
    target = urlsplit(uri)
    if (target.scheme != "mongodb" or target.hostname not in ("localhost", "127.0.0.1", "::1")
            or "," in target.netloc):
        raise ValueError("Expected a single local MongoDB server")
    return MongoClient(uri, directConnection=True, serverSelectionTimeoutMS=timeout)


def initialize():
    if os.environ["MONGO_DB"] != "shramii_phase1":
        raise ValueError("Expected shramii_phase1")
    with local_client(5000) as client:
        client.admin.command("ping")
        db = client[os.environ["MONGO_DB"]]
        existing = db.list_collection_names()
        for name, field in COLLECTIONS.items():
            if name not in existing:
                db.create_collection(name, validator={"$jsonSchema": {
                    "bsonType": "object",
                    "required": ["event_id", "visit_id", field],
                    "properties": {
                        "event_id": {"bsonType": "string"},
                        "visit_id": {"bsonType": "string"},
                        field: {"bsonType": "object" if field == "details" else "string"},
                    },
                }})
            db[name].create_index("visit_id")
            db[name].create_index("event_id", unique=True)
            print(name, db[name].count_documents({}))
