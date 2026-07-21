"""Dataset-registry SQLite schema — the BNA shell's dataset store.

The engine owns the *run-store* tables (``computed_stages`` / ``run_manifests`` /
``run_stages``); this module owns the *dataset* tables (``data_files`` / ``datasets`` /
``dataset_files`` / ``run_datasets``). Both sets of tables share one ``metadata.db`` per
city and one ``get_connection`` (from ``engine.db``), but the split keeps dataset
management (roles, provenance, dedup) out of the domain-free engine (index §2 / §4-B4):
the engine references a dataset only opaquely via the run's ``config_snapshot``.

``run_datasets`` FK-references ``run_manifests(run_id)`` (an engine table) and
``datasets(dataset_id)`` (a table here); both are created idempotently in the same DB,
so table-creation order across the two schemas does not matter.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from bikescore_app.engine.db import get_connection

DATASET_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS data_files (
    file_id             TEXT PRIMARY KEY,
    role                TEXT NOT NULL,
    origin              TEXT NOT NULL,
    vintage_tag         TEXT NOT NULL,
    content_hash        TEXT NOT NULL,
    local_file_path     TEXT NOT NULL,
    source_url          TEXT,
    source_content_hash TEXT,
    derived_from_file_id TEXT REFERENCES data_files(file_id),
    derived_at          TIMESTAMP,
    derivation_tool     TEXT,
    acquired_at         TIMESTAMP NOT NULL,
    size_mb             REAL,
    source_available    INTEGER NOT NULL DEFAULT 1,
    protected           INTEGER NOT NULL DEFAULT 0,
    tags                TEXT
);

CREATE TABLE IF NOT EXISTS datasets (
    dataset_id   TEXT PRIMARY KEY,
    name         TEXT,
    description  TEXT,
    created_at   TIMESTAMP NOT NULL,
    protected    INTEGER NOT NULL DEFAULT 0,
    tags         TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_datasets_name
    ON datasets(name) WHERE name IS NOT NULL;

CREATE TABLE IF NOT EXISTS dataset_files (
    dataset_id  TEXT NOT NULL REFERENCES datasets(dataset_id),
    role        TEXT NOT NULL,
    file_id     TEXT NOT NULL REFERENCES data_files(file_id),
    PRIMARY KEY (dataset_id, role),
    FOREIGN KEY(dataset_id) REFERENCES datasets(dataset_id),
    FOREIGN KEY(file_id) REFERENCES data_files(file_id)
);

CREATE TABLE IF NOT EXISTS run_datasets (
    run_id      TEXT NOT NULL,
    dataset_id  TEXT NOT NULL,
    source_name TEXT NOT NULL,
    PRIMARY KEY (run_id, source_name),
    FOREIGN KEY(dataset_id) REFERENCES datasets(dataset_id)
);
"""


def create_dataset_schema(db_path: Path) -> None:
    """Create the dataset-registry tables in db_path. Idempotent."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    try:
        for statement in DATASET_SCHEMA_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                conn.execute(stmt)
        conn.commit()
    finally:
        conn.close()


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Return the hex SHA-256 of a file, read in chunks (app-owned; no core private)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()
