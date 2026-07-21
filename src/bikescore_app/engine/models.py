"""Run-store data models — one dataclass per run-store SQLite table.

The run store records *what a run did*: which stages it computed (``ComputedStage``,
the content-addressed cache), the run itself (``RunManifest``), and the stage matrix
tying them together (``RunStage``). JSON columns are (de)serialized in
``to_db_row`` / ``from_db_row``. These are domain-free — a "stage" here is just a named
hashable unit of computation; nothing about bikes, OSM, or scoring appears.

Dataset/data-file models are deliberately absent — dataset management (naming,
versioning, provenance, dedup) is the app's dataset service (Phase 38j), not the
engine's run store.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Self

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def new_ulid() -> str:
    """Generate a time-sortable 26-char Crockford base-32 ULID."""
    ts_ms = int(time.time() * 1000)
    rand = int.from_bytes(os.urandom(10), "big")
    n = (ts_ms << 80) | rand
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[n & 0x1F])
        n >>= 5
    return "".join(reversed(chars))


def _dt_to_iso(dt: datetime) -> str:
    return dt.isoformat()


def _dt_from_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@dataclass
class ComputedStage:
    """One content-addressed stage output — the cache row keyed by ``stage_hash``."""

    stage_hash: str
    stage_name: str
    stage_version: str
    param_snapshot: dict[str, Any]
    input_hashes: list[str]
    output_directory: str
    computed_at: datetime
    execution_time_ms: int
    output_summary: dict[str, Any] | None = None

    def to_db_row(self) -> dict[str, Any]:
        return {
            "stage_hash": self.stage_hash,
            "stage_name": self.stage_name,
            "stage_version": self.stage_version,
            "param_snapshot": json.dumps(self.param_snapshot, sort_keys=True),
            "input_hashes": json.dumps(self.input_hashes),
            "output_directory": self.output_directory,
            "output_summary": (
                json.dumps(self.output_summary)
                if self.output_summary is not None
                else None
            ),
            "computed_at": _dt_to_iso(self.computed_at),
            "execution_time_ms": self.execution_time_ms,
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> Self:
        summary_raw = row.get("output_summary")
        return cls(
            stage_hash=row["stage_hash"],
            stage_name=row["stage_name"],
            stage_version=row["stage_version"],
            param_snapshot=json.loads(row["param_snapshot"]),
            input_hashes=json.loads(row["input_hashes"]),
            output_directory=row["output_directory"],
            computed_at=_dt_from_iso(row["computed_at"]),
            execution_time_ms=row["execution_time_ms"],
            output_summary=json.loads(summary_raw) if summary_raw else None,
        )


@dataclass
class RunManifest:
    """One run — its status, effective-config snapshot, and lifecycle timestamps."""

    run_id: str
    city_slug: str
    status: str
    config_snapshot: dict[str, Any]
    created_at: datetime
    name: str | None = None
    error_message: str | None = None
    completed_at: datetime | None = None
    protected: bool = False
    tags: list[str] = field(default_factory=list)

    def to_db_row(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "city_slug": self.city_slug,
            "name": self.name,
            "status": self.status,
            "config_snapshot": json.dumps(self.config_snapshot),
            "error_message": self.error_message,
            "created_at": _dt_to_iso(self.created_at),
            "completed_at": _dt_to_iso(self.completed_at) if self.completed_at else None,
            "protected": 1 if self.protected else 0,
            "tags": json.dumps(self.tags),
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> Self:
        tags_raw = row.get("tags")
        completed_raw = row.get("completed_at")
        return cls(
            run_id=row["run_id"],
            city_slug=row["city_slug"],
            status=row["status"],
            config_snapshot=(
                json.loads(row["config_snapshot"]) if row.get("config_snapshot") else {}
            ),
            created_at=_dt_from_iso(row["created_at"]),
            name=row.get("name"),
            error_message=row.get("error_message"),
            completed_at=_dt_from_iso(completed_raw) if completed_raw else None,
            protected=bool(row.get("protected", 0)),
            tags=json.loads(tags_raw) if tags_raw else [],
        )


@dataclass
class RunStage:
    """One (run, stage) cell — which ``stage_hash`` a run used and whether it computed it."""

    run_id: str
    stage_name: str
    stage_hash: str
    computed_here: bool

    def to_db_row(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "stage_name": self.stage_name,
            "stage_hash": self.stage_hash,
            "computed_here": 1 if self.computed_here else 0,
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> Self:
        return cls(
            run_id=row["run_id"],
            stage_name=row["stage_name"],
            stage_hash=row["stage_hash"],
            computed_here=bool(row["computed_here"]),
        )
