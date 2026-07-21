"""SQLite connection + run-store schema for the content-addressed run cache.

Three tables, all domain-free:

- ``computed_stages`` — the content-addressed cache: one row per unique
  ``stage_hash``, pointing at the directory that hash's output lives in.
- ``run_manifests`` — one row per run (status, effective-config snapshot, lifecycle).
- ``run_stages`` — the (run, stage) matrix: which ``stage_hash`` each run used, and
  whether the run computed it (``computed_here=1``) or reused a prior one (``0``).

Dataset/data-file tables live in the app's dataset store (Phase 38j), not here — the
run store references datasets only opaquely via the config snapshot.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS computed_stages (
    stage_hash        TEXT PRIMARY KEY,
    stage_name        TEXT NOT NULL,
    stage_version     TEXT NOT NULL,
    param_snapshot    TEXT NOT NULL,
    input_hashes      TEXT NOT NULL,
    output_directory  TEXT NOT NULL,
    output_summary    TEXT,
    computed_at       TIMESTAMP NOT NULL,
    execution_time_ms INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS run_manifests (
    run_id              TEXT PRIMARY KEY,
    city_slug           TEXT NOT NULL,
    name                TEXT,
    status              TEXT NOT NULL,
    config_snapshot     TEXT NOT NULL,
    error_message       TEXT,
    created_at          TIMESTAMP NOT NULL,
    completed_at        TIMESTAMP,
    protected           INTEGER NOT NULL DEFAULT 0,
    tags                TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_run_manifests_name
    ON run_manifests(city_slug, name) WHERE name IS NOT NULL AND name != '';

CREATE TABLE IF NOT EXISTS run_stages (
    run_id        TEXT NOT NULL,
    stage_name    TEXT NOT NULL,
    stage_hash    TEXT NOT NULL,
    computed_here INTEGER NOT NULL,
    PRIMARY KEY (run_id, stage_name),
    FOREIGN KEY(run_id) REFERENCES run_manifests(run_id),
    FOREIGN KEY(stage_hash) REFERENCES computed_stages(stage_hash)
);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with WAL mode, busy timeout, and FK enforcement."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def create_schema(db_path: Path) -> None:
    """Create all run-store tables in db_path. Idempotent — safe on an existing DB."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    try:
        for statement in SCHEMA_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                conn.execute(stmt)
        conn.commit()
    finally:
        conn.close()
