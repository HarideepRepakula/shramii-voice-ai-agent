import os
from uuid import uuid4

# Set before importing LangChain so its callbacks also stay local during pytest.
os.environ["LANGSMITH_TRACING"] = "false"

import pytest
from langsmith import tracing_context
from psycopg import sql
from pymongo import MongoClient

from app.storage.events import Calls
from app.simulate import offline
from db.seed import postgres, seed, tomorrow


@pytest.fixture(autouse=True)
def isolate_traces():
    # Only the explicit submission run should upload examples.
    with tracing_context(enabled=False):
        yield


@pytest.fixture
def session():
    """Private schema and database for each case, including real commits."""
    name = "test_shramii_" + uuid4().hex
    schema = sql.Identifier(name)
    with postgres.connect() as db, MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=3000) as client:
        db.autocommit = True
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            db.execute(sql.SQL("SET search_path TO {}").format(schema))
            seed(db, tomorrow())
            mongo = client[name]
            calls = Calls(db, mongo, offline)
            calls.schema = schema
            yield calls
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
            client.drop_database(name)


@pytest.fixture
def send(session):
    def submit(text, customer="C1", event=None):
        return session.turn(f"{tomorrow()}-{customer}", event or str(uuid4()), text)
    return submit
