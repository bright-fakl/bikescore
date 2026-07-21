"""Stage service: queries over computed stage metadata (the content-addressed cache)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from bikescore_app.engine.db import create_schema, get_connection
from bikescore_app.engine.models import ComputedStage, RunManifest


class StageNotFoundError(KeyError): ...


class StageService:
    def __init__(self, city_dir: Path) -> None:
        self.city_dir = Path(city_dir)
        self.db_path = self.city_dir / ".bikescore" / "metadata.db"

    def _conn(self) -> sqlite3.Connection:
        if not self.db_path.exists():
            create_schema(self.db_path)
        return get_connection(self.db_path)

    def list_stages(
        self,
        run_id: str | None = None,
        stage_name: str | None = None,
    ) -> list[ComputedStage]:
        """Filter by run (via run_stages join) and/or stage_name."""
        conn = self._conn()
        try:
            if run_id is not None:
                rows = conn.execute(
                    """
                    SELECT cs.* FROM computed_stages cs
                    JOIN run_stages rs ON cs.stage_hash = rs.stage_hash
                    WHERE rs.run_id = ?
                    ORDER BY cs.computed_at DESC
                    """,
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM computed_stages ORDER BY computed_at DESC"
                ).fetchall()
        finally:
            conn.close()

        results = [ComputedStage.from_db_row(dict(r)) for r in rows]
        if stage_name is not None:
            results = [s for s in results if s.stage_name == stage_name]
        return results

    def get_stage(self, stage_hash: str) -> ComputedStage:
        """Raises StageNotFoundError if missing."""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM computed_stages WHERE stage_hash = ?", (stage_hash,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise StageNotFoundError(stage_hash)
        return ComputedStage.from_db_row(dict(row))

    def list_versions(self, stage_name: str) -> list[ComputedStage]:
        """All computed versions of this stage, newest computed_at first."""
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT * FROM computed_stages
                WHERE stage_name = ?
                ORDER BY computed_at DESC
                """,
                (stage_name,),
            ).fetchall()
        finally:
            conn.close()
        return [ComputedStage.from_db_row(dict(r)) for r in rows]

    def get_stage_runs(self, stage_hash: str) -> list[RunManifest]:
        """All runs that have ever referenced this stage_hash."""
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT rm.* FROM run_manifests rm
                JOIN run_stages rs ON rm.run_id = rs.run_id
                WHERE rs.stage_hash = ?
                ORDER BY rm.created_at DESC
                """,
                (stage_hash,),
            ).fetchall()
        finally:
            conn.close()
        return [RunManifest.from_db_row(dict(r)) for r in rows]

    def get_upstream(self, stage_hash: str, full: bool = False) -> list[ComputedStage]:
        """full=False: immediate upstream stages; full=True: all ancestors."""
        if not full:
            stage = self.get_stage(stage_hash)
            results = []
            for h in stage.input_hashes:
                try:
                    results.append(self.get_stage(h))
                except StageNotFoundError:
                    pass
            return results

        visited: set[str] = set()
        queue = [stage_hash]
        results: list[ComputedStage] = []
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            try:
                stage = self.get_stage(current)
            except StageNotFoundError:
                continue
            if current != stage_hash:
                results.append(stage)
            queue.extend(stage.input_hashes)
        return results

    def get_downstream(self, stage_hash: str) -> list[ComputedStage]:
        """All computed stages in any run that list this hash in their input_hashes."""
        all_stages = self.list_stages()
        return [s for s in all_stages if stage_hash in s.input_hashes]
