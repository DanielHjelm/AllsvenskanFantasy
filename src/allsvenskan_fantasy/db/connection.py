"""Thin sqlite3 connection helper. No ORM -- plain SQL, dict-like rows."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def get_connection(db_path: Path, check_same_thread: bool = True) -> sqlite3.Connection:
    """check_same_thread=False is needed by the Streamlit dashboard, which caches one
    connection (via st.cache_resource) but can run page scripts on different threads.
    The ingestion pipeline is single-threaded and should keep the default True.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
