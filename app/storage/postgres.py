"""Create only the local Shramii database, then open it."""
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict

NAME = "shramii_phase1"


def local_url():
    url = os.environ["POSTGRES_URL"]
    config = conninfo_to_dict(url)
    if (config.get("dbname") != NAME or config.get("host") not in ("localhost", "127.0.0.1")
            or config.get("hostaddr", os.getenv("PGHOSTADDR")) not in (None, "127.0.0.1", "::1")
            or "service" in config or os.getenv("PGSERVICE")):
        raise ValueError("Expected a local shramii_phase1 URL")
    return url


def connect():
    url = local_url()
    with psycopg.connect(url, dbname="postgres", autocommit=True, connect_timeout=5) as admin:
        exists = admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (NAME,)).fetchone()
        if not exists:
            admin.execute("CREATE DATABASE shramii_phase1")
    return psycopg.connect(url, connect_timeout=5)
