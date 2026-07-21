"""Dataset service — file-level + combination-level dedup over the dataset store.

Ports bna-core's ``DatasetService`` onto the app's dataset store (``bna/dataset_store``)
and ``engine.db`` connection. The engine's run store deliberately knows nothing about
datasets; this service is where a "dataset" (a named ``{role: file_id}`` combination with
provenance and dedup) actually lives.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from bikescore_app.bna.dataset_store import create_dataset_schema
from bikescore_app.bna.models import DataFile, Dataset, new_ulid
from bikescore_app.engine.db import create_schema, get_connection


class DatasetNotFoundError(KeyError): ...
class DatasetInUseError(RuntimeError): ...
class DatasetProtectedError(RuntimeError): ...
class DataFileNotFoundError(KeyError): ...


class DatasetService:
    def __init__(self, city_dir: Path) -> None:
        self.city_dir = Path(city_dir)
        self.db_path = self.city_dir / ".bikescore" / "metadata.db"

    def _conn(self) -> sqlite3.Connection:
        # A city's metadata.db carries both schemas: the dataset store (here) and the
        # run store (engine). ``resolve_dataset_ref("last")`` / ``get_dependent_run_ids``
        # join ``run_manifests``, so ensure the run-store tables exist too.
        create_schema(self.db_path)
        create_dataset_schema(self.db_path)
        return get_connection(self.db_path)

    # ── data_files: read ────────────────────────────────────────────────────

    def get_data_file(self, file_id: str) -> DataFile:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM data_files WHERE file_id = ?", (file_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise DataFileNotFoundError(file_id)
        return DataFile.from_db_row(dict(row))

    def find_data_file(self, role: str, content_hash: str) -> DataFile | None:
        """Existing row with the same (role, content_hash), if any."""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM data_files WHERE role = ? AND content_hash = ?",
                (role, content_hash),
            ).fetchone()
        finally:
            conn.close()
        return DataFile.from_db_row(dict(row)) if row is not None else None

    def resolve_file_by_vintage(
        self, role: str, vintage_tag: str, tags: list[str] | None = None,
    ) -> DataFile:
        """Most recent acquired_at among rows matching (role, vintage_tag) [and tags]."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM data_files WHERE role = ? AND vintage_tag = ? "
                "ORDER BY acquired_at DESC",
                (role, vintage_tag),
            ).fetchall()
        finally:
            conn.close()
        for row in rows:
            data_file = DataFile.from_db_row(dict(row))
            if tags is None or set(tags) <= set(data_file.tags):
                return data_file
        raise DataFileNotFoundError(f"role={role!r} vintage_tag={vintage_tag!r}")

    def list_data_files(self, role: str | None = None) -> list[DataFile]:
        conn = self._conn()
        try:
            if role is not None:
                rows = conn.execute(
                    "SELECT * FROM data_files WHERE role = ? ORDER BY acquired_at DESC",
                    (role,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM data_files ORDER BY acquired_at DESC"
                ).fetchall()
            return [DataFile.from_db_row(dict(r)) for r in rows]
        finally:
            conn.close()

    # ── data_files: write ───────────────────────────────────────────────────

    def register_file(
        self,
        role: str,
        origin: str,
        vintage_tag: str,
        local_file_path: str,
        content_hash: str,
        source_url: str | None = None,
        source_content_hash: str | None = None,
        derived_from_file_id: str | None = None,
        derived_at: datetime | None = None,
        derivation_tool: str | None = None,
        size_mb: float | None = None,
        tags: list[str] | None = None,
    ) -> DataFile:
        """Insert a new data_files row, or return the existing (role, content_hash) row."""
        existing = self.find_data_file(role, content_hash)
        if existing is not None:
            return existing

        data_file = DataFile(
            file_id=new_ulid(),
            role=role,
            origin=origin,
            vintage_tag=vintage_tag,
            content_hash=content_hash,
            local_file_path=local_file_path,
            acquired_at=datetime.now(tz=UTC),
            source_url=source_url,
            source_content_hash=source_content_hash,
            derived_from_file_id=derived_from_file_id,
            derived_at=derived_at,
            derivation_tool=derivation_tool,
            size_mb=size_mb,
            source_available=True,
            protected=False,
            tags=tags or [],
        )
        row = data_file.to_db_row()
        conn = self._conn()
        try:
            conn.execute(
                """
                INSERT INTO data_files
                    (file_id, role, origin, vintage_tag, content_hash, local_file_path,
                     source_url, source_content_hash, derived_from_file_id, derived_at,
                     derivation_tool, acquired_at, size_mb, source_available, protected,
                     tags)
                VALUES
                    (:file_id, :role, :origin, :vintage_tag, :content_hash,
                     :local_file_path, :source_url, :source_content_hash,
                     :derived_from_file_id, :derived_at, :derivation_tool, :acquired_at,
                     :size_mb, :source_available, :protected, :tags)
                """,
                row,
            )
            conn.commit()
        finally:
            conn.close()
        return data_file

    # ── datasets (combinations): read ───────────────────────────────────────

    def _files_for_dataset(self, conn: sqlite3.Connection, dataset_id: str) -> dict[str, str]:
        rows = conn.execute(
            "SELECT role, file_id FROM dataset_files WHERE dataset_id = ?", (dataset_id,)
        ).fetchall()
        return {r["role"]: r["file_id"] for r in rows}

    def list_datasets(self) -> list[Dataset]:
        """All datasets for this city, newest created_at first."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM datasets ORDER BY created_at DESC"
            ).fetchall()
            return [
                Dataset.from_db_row(dict(r), self._files_for_dataset(conn, r["dataset_id"]))
                for r in rows
            ]
        finally:
            conn.close()

    def get_dataset(self, dataset_id_or_name: str) -> Dataset:
        """Resolve by dataset_id first, then by name. Raise DatasetNotFoundError if neither."""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id_or_name,)
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT * FROM datasets WHERE name = ?", (dataset_id_or_name,)
                ).fetchone()
            if row is None:
                raise DatasetNotFoundError(dataset_id_or_name)
            files = self._files_for_dataset(conn, row["dataset_id"])
        finally:
            conn.close()
        return Dataset.from_db_row(dict(row), files)

    def resolve_dataset_ref(self, ref: str) -> Dataset:
        """ref is a dataset_id, a name, or the literal "last" (most recently completed run)."""
        if ref == "last":
            conn = self._conn()
            try:
                row = conn.execute(
                    """
                    SELECT rd.dataset_id
                    FROM run_datasets rd
                    JOIN run_manifests rm ON rm.run_id = rd.run_id
                    WHERE rm.completed_at IS NOT NULL
                    ORDER BY rm.completed_at DESC
                    LIMIT 1
                    """
                ).fetchone()
            finally:
                conn.close()
            if row is None:
                raise DatasetNotFoundError("last")
            return self.get_dataset(row["dataset_id"])
        return self.get_dataset(ref)

    def resolve_dataset_paths(self, dataset_id: str) -> dict[str, Path]:
        """Resolve a dataset id into ``{role: absolute Path}`` on disk."""
        dataset = self.get_dataset(dataset_id)
        return {
            role: self.city_dir / self.get_data_file(file_id).local_file_path
            for role, file_id in dataset.files.items()
        }

    def get_dependent_run_ids(self, dataset_id: str) -> list[str]:
        """run_ids referencing this dataset via the run_datasets join table."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT run_id FROM run_datasets WHERE dataset_id = ?", (dataset_id,)
            ).fetchall()
            return [r["run_id"] for r in rows]
        finally:
            conn.close()

    # ── datasets (combinations): write ──────────────────────────────────────

    def find_or_create_dataset(
        self,
        files: dict[str, str],
        name: str | None = None,
        description: str | None = None,
    ) -> Dataset:
        """Reuse an existing dataset with the exact same ``{role: file_id}`` else create it."""
        conn = self._conn()
        try:
            existing_id = self._find_matching_dataset(conn, files)
            if existing_id is not None:
                if name is not None or description is not None:
                    row = conn.execute(
                        "SELECT name, description FROM datasets WHERE dataset_id = ?",
                        (existing_id,),
                    ).fetchone()
                    new_name = row["name"] if row["name"] is not None else name
                    new_description = (
                        row["description"] if row["description"] is not None else description
                    )
                    if new_name != row["name"] or new_description != row["description"]:
                        conn.execute(
                            "UPDATE datasets SET name = ?, description = ? WHERE dataset_id = ?",
                            (new_name, new_description, existing_id),
                        )
                        conn.commit()
                return self.get_dataset(existing_id)

            dataset_id = new_ulid()
            created_at = datetime.now(tz=UTC)
            conn.execute("BEGIN")
            try:
                conn.execute(
                    "INSERT INTO datasets (dataset_id, name, description, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (dataset_id, name, description, created_at.isoformat()),
                )
                conn.executemany(
                    "INSERT INTO dataset_files (dataset_id, role, file_id) VALUES (?, ?, ?)",
                    [(dataset_id, role, file_id) for role, file_id in files.items()],
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        finally:
            conn.close()
        return Dataset(
            dataset_id=dataset_id, created_at=created_at, name=name,
            description=description, files=dict(files),
        )

    def _find_matching_dataset(self, conn: sqlite3.Connection, files: dict[str, str]) -> str | None:
        if not files:
            candidates = conn.execute(
                "SELECT dataset_id FROM datasets d "
                "WHERE NOT EXISTS (SELECT 1 FROM dataset_files df WHERE df.dataset_id = d.dataset_id)"
            ).fetchall()
            return candidates[0]["dataset_id"] if candidates else None

        placeholders = ",".join("?" * len(files))
        rows = conn.execute(
            f"""
            SELECT dataset_id FROM dataset_files
            WHERE role || ':' || file_id IN ({placeholders})
            GROUP BY dataset_id
            HAVING COUNT(*) = ?
            """,
            [f"{role}:{file_id}" for role, file_id in files.items()] + [len(files)],
        ).fetchall()
        for row in rows:
            dataset_id = row["dataset_id"]
            total = conn.execute(
                "SELECT COUNT(*) AS n FROM dataset_files WHERE dataset_id = ?", (dataset_id,)
            ).fetchone()["n"]
            if total == len(files):
                return dataset_id
        return None

    def delete(self, dataset_id: str, cascade: bool = False) -> None:
        """Delete a dataset combination (datasets + dataset_files rows)."""
        ds = self.get_dataset(dataset_id)
        if self._is_protected(dataset_id):
            raise DatasetProtectedError(
                f"Dataset {dataset_id!r} is protected; unprotect before deleting"
            )

        dep_run_ids = self.get_dependent_run_ids(ds.dataset_id)
        if dep_run_ids and not cascade:
            raise DatasetInUseError(
                f"Dataset {dataset_id!r} is referenced by runs: {dep_run_ids}; "
                "use cascade=True to force deletion"
            )

        conn = self._conn()
        try:
            if dep_run_ids and cascade:
                conn.executemany(
                    """
                    UPDATE run_manifests
                       SET status = 'failed',
                           error_message = 'dataset deleted'
                     WHERE run_id = ?
                    """,
                    [(rid,) for rid in dep_run_ids],
                )
            conn.execute("DELETE FROM run_datasets WHERE dataset_id = ?", (ds.dataset_id,))
            conn.execute("DELETE FROM dataset_files WHERE dataset_id = ?", (ds.dataset_id,))
            conn.execute("DELETE FROM datasets WHERE dataset_id = ?", (ds.dataset_id,))
            conn.commit()
        finally:
            conn.close()

    def protect(self, dataset_id: str) -> None:
        self._assert_exists(dataset_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE datasets SET protected = 1 WHERE dataset_id = ?", (dataset_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def unprotect(self, dataset_id: str) -> None:
        self._assert_exists(dataset_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE datasets SET protected = 0 WHERE dataset_id = ?", (dataset_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def _is_protected(self, dataset_id: str) -> bool:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT protected FROM datasets WHERE dataset_id = ?", (dataset_id,)
            ).fetchone()
        finally:
            conn.close()
        return bool(row["protected"]) if row is not None else False

    def tag(self, dataset_id: str, tags: list[str]) -> None:
        """Replace tags list (not append) on the `datasets` row."""
        self._assert_exists(dataset_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE datasets SET tags = ? WHERE dataset_id = ?",
                (json.dumps(tags), dataset_id),
            )
            conn.commit()
        finally:
            conn.close()

    def update_meta(
        self,
        dataset_id: str,
        name: str | None = None,
        description: str | None = None,
    ) -> None:
        """Update mutable metadata fields (name, description)."""
        self._assert_exists(dataset_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE datasets SET name = ?, description = ? WHERE dataset_id = ?",
                (name, description, dataset_id),
            )
            conn.commit()
        finally:
            conn.close()

    def _assert_exists(self, dataset_id: str) -> None:
        self.get_dataset(dataset_id)  # raises DatasetNotFoundError if missing


def resolve_active_dataset_inputs(
    active_id: str | None, ds_service: DatasetService
) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve a dataset id into per-role file_ids and content_hashes.

    Returns (dataset_files, dataset_content_hashes), both role -> value.
    Returns ({}, {}) if active_id is None.
    """
    if active_id is None:
        return {}, {}
    dataset = ds_service.get_dataset(active_id)
    dataset_files = dict(dataset.files)
    dataset_content_hashes = {
        role: ds_service.get_data_file(file_id).content_hash
        for role, file_id in dataset_files.items()
    }
    return dataset_files, dataset_content_hashes
