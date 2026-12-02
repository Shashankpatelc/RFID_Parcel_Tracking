"""SQLite connection management and schema bootstrap."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g

from backend.config import BASE_DIR

SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"


def connect(path) -> sqlite3.Connection:
    """Open a connection with dict-like rows and foreign keys enforced."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path=None, schema_path=None) -> None:
    """Create tables/indexes and seed default checkpoints (idempotent)."""
    if path is None:
        path = current_app.config["DATABASE"]
    schema_file = Path(schema_path) if schema_path else SCHEMA_PATH
    conn = connect(path)
    try:
        conn.executescript(schema_file.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    """Per-request connection, cached on the application context."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exception=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app) -> None:
    """Register the teardown hook that closes request connections."""
    app.teardown_appcontext(close_db)


def query_all(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()


def query_one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()


def execute(conn, sql, params=()):
    """Run a single statement and commit; returns the cursor."""
    cursor = conn.execute(sql, params)
    conn.commit()
    return cursor
