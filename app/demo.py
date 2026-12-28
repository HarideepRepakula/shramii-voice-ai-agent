"""One dedicated, versioned mock dataset. Reset switches versions without deleting data."""
import os
from contextlib import contextmanager
from uuid import uuid4

import psycopg
from psycopg import sql
from fastapi import HTTPException

from db.seed import postgres, seed, tomorrow
from app.storage.mongo import COLLECTIONS, local_client


def connect():
    try:
        url = postgres.local_url()
    except (ValueError, KeyError):
        raise HTTPException(503, "Expected local mock PostgreSQL") from None
    return psycopg.connect(url, autocommit=True, connect_timeout=3)


def mongo_client():
    if os.environ["MONGO_DB"] != postgres.NAME:
        raise HTTPException(503, "Expected mock MongoDB")
    try:
        return local_client(2000)
    except (ValueError, KeyError):
        raise HTTPException(503, "Expected local mock MongoDB") from None


def select_schema(db, version):
    name = "shramii_demo_" + version.hex
    db.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(name)))
    return name


def activate(db, mongo, *, reset=False):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(730404)")
        db.execute("""CREATE TABLE IF NOT EXISTS public.shramii_demo_active
                      (singleton boolean PRIMARY KEY CHECK(singleton), version uuid NOT NULL,
                       service_date date NOT NULL)""")
        row = db.execute("SELECT version,service_date FROM public.shramii_demo_active").fetchone()
        day = tomorrow()
        if row and not reset:
            if row[1] != day:
                select_schema(db, row[0])
                seed(db, day)
                db.execute("UPDATE public.shramii_demo_active SET service_date=%s", (day,))
            return row[0]
        version = uuid4()
        name = "shramii_demo_" + version.hex
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        select_schema(db, version)
        seed(db, day)
        for key in COLLECTIONS:
            mongo[name + "_" + key].create_index("event_id", unique=True)
        db.execute("""INSERT INTO public.shramii_demo_active VALUES (true,%s,%s)
                      ON CONFLICT(singleton) DO UPDATE SET version=excluded.version,
                      service_date=excluded.service_date""", (version, day))
        return version


@contextmanager
def stores():
    with connect() as db, mongo_client() as client:
        if client.address[0] not in ("localhost", "127.0.0.1", "::1"):
            raise HTTPException(503, "Expected local mock MongoDB")
        yield db, client[postgres.NAME]


def dataset():
    with stores() as (db, mongo):
        version = activate(db, mongo)
        prefix = select_schema(db, version)
        yield db, {k: mongo[prefix + "_" + k] for k in COLLECTIONS}, version
