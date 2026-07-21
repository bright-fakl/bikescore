"""Dataset-store data models — the BNA shell's dataset registry rows.

The engine's run store (``engine/models.py``) is domain-free and deliberately omits
dataset management. Datasets are the BNA shell's concern: acquisition produces
role-named files (``osm``, ``boundary``, ``census``, ``lodes_main``, ``lodes_aux``) that
are registered (with file-level + combination-level dedup) as ``DataFile`` /
``Dataset`` rows and referenced from a run via ``RunDataset``.

These live under ``bna/`` (not ``engine/``) precisely because "what a dataset *is*"
(roles, provenance, vintage, dedup) is algorithm-specific plumbing, whereas the engine
only ever sees opaque ``{role: path}`` dataset inputs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Self

from bikescore_app.engine.models import new_ulid

__all__ = ["DataFile", "Dataset", "RunDataset", "new_ulid"]


def _dt_to_iso(dt: datetime) -> str:
    return dt.isoformat()


def _dt_from_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@dataclass
class DataFile:
    """One acquired/derived input file, content-addressed and deduped by (role, hash)."""

    file_id: str
    role: str
    origin: str  # "auto" | "manual"
    vintage_tag: str
    content_hash: str
    local_file_path: str
    acquired_at: datetime
    source_url: str | None = None
    source_content_hash: str | None = None
    derived_from_file_id: str | None = None
    derived_at: datetime | None = None
    derivation_tool: str | None = None
    size_mb: float | None = None
    source_available: bool = True
    protected: bool = False
    tags: list[str] = field(default_factory=list)

    def to_db_row(self) -> dict[str, Any]:
        return {
            "file_id": self.file_id,
            "role": self.role,
            "origin": self.origin,
            "vintage_tag": self.vintage_tag,
            "content_hash": self.content_hash,
            "local_file_path": self.local_file_path,
            "source_url": self.source_url,
            "source_content_hash": self.source_content_hash,
            "derived_from_file_id": self.derived_from_file_id,
            "derived_at": _dt_to_iso(self.derived_at) if self.derived_at else None,
            "derivation_tool": self.derivation_tool,
            "acquired_at": _dt_to_iso(self.acquired_at),
            "size_mb": self.size_mb,
            "source_available": 1 if self.source_available else 0,
            "protected": 1 if self.protected else 0,
            "tags": json.dumps(self.tags),
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> Self:
        tags_raw = row.get("tags")
        derived_at_raw = row.get("derived_at")
        return cls(
            file_id=row["file_id"],
            role=row["role"],
            origin=row["origin"],
            vintage_tag=row["vintage_tag"],
            content_hash=row["content_hash"],
            local_file_path=row["local_file_path"],
            source_url=row.get("source_url"),
            source_content_hash=row.get("source_content_hash"),
            derived_from_file_id=row.get("derived_from_file_id"),
            derived_at=_dt_from_iso(derived_at_raw) if derived_at_raw else None,
            derivation_tool=row.get("derivation_tool"),
            acquired_at=_dt_from_iso(row["acquired_at"]),
            size_mb=row.get("size_mb"),
            source_available=bool(row.get("source_available", 1)),
            protected=bool(row.get("protected", 0)),
            tags=json.loads(tags_raw) if tags_raw else [],
        )


@dataclass
class Dataset:
    """A named combination of ``DataFile`` rows keyed by role (``{role: file_id}``)."""

    dataset_id: str
    created_at: datetime
    name: str | None = None
    description: str | None = None
    protected: bool = False
    tags: list[str] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)  # role -> file_id

    def to_db_row(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "name": self.name,
            "description": self.description,
            "created_at": _dt_to_iso(self.created_at),
            "protected": 1 if self.protected else 0,
            "tags": json.dumps(self.tags),
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any], files: dict[str, str] | None = None) -> Self:
        tags_raw = row.get("tags")
        return cls(
            dataset_id=row["dataset_id"],
            created_at=_dt_from_iso(row["created_at"]),
            name=row.get("name"),
            description=row.get("description"),
            protected=bool(row.get("protected", 0)),
            tags=json.loads(tags_raw) if tags_raw else [],
            files=files or {},
        )


@dataclass
class RunDataset:
    """One (run, dataset) reference — which dataset a run consumed under a source name."""

    run_id: str
    dataset_id: str
    source_name: str

    def to_db_row(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "dataset_id": self.dataset_id,
            "source_name": self.source_name,
        }

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> Self:
        return cls(
            run_id=row["run_id"],
            dataset_id=row["dataset_id"],
            source_name=row["source_name"],
        )
