"""Validation service — a workspace wrapper over core's parity comparators (index §5).

There is **one** comparison implementation, in the core library
(``bikescore_bna.validation.compare_dataframes`` / ``bikescore_bna.parity``), and two entry
points: the core test harness (``score_city`` result vs a reference dir) and this
service. This service adds only *workspace resolution*: it reads a stored run's stage
output directories from the run store, wraps them in a core ``ScoreResult``, and hands
that to ``bikescore_bna.parity`` — so the app and core validate through identical code.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

from bikescore.engine.db import create_schema, get_connection

if TYPE_CHECKING:
    from bikescore_bna.parity import StageParity


class RunNotFoundError(KeyError): ...


class ValidationService:
    """Validate a stored run's cached stage outputs against a reference directory."""

    def __init__(self, city_dir: Path) -> None:
        self.city_dir = Path(city_dir)
        self.db_path = self.city_dir / ".bikescore" / "metadata.db"

    def _conn(self) -> sqlite3.Connection:
        if not self.db_path.exists():
            create_schema(self.db_path)
        return get_connection(self.db_path)

    def resolve_run_stage_dirs(self, run_id: str | None = None) -> dict[str, Path]:
        """Map each stage in a run to its cached output directory (absolute paths).

        ``run_id=None`` selects the most recently created run that has stage outputs.
        Raises ``RunNotFoundError`` when no such run exists.
        """
        conn = self._conn()
        try:
            if run_id is None:
                row = conn.execute(
                    """
                    SELECT rm.run_id
                      FROM run_manifests rm
                      JOIN run_stages rs ON rs.run_id = rm.run_id
                     GROUP BY rm.run_id
                     ORDER BY rm.created_at DESC
                     LIMIT 1
                    """
                ).fetchone()
                if row is None:
                    raise RunNotFoundError("no run with stage outputs")
                run_id = row["run_id"]

            rows = conn.execute(
                """
                SELECT rs.stage_name, cs.output_directory
                  FROM run_stages rs
                  JOIN computed_stages cs ON rs.stage_hash = cs.stage_hash
                 WHERE rs.run_id = ?
                """,
                (run_id,),
            ).fetchall()
        finally:
            conn.close()

        if not rows:
            raise RunNotFoundError(run_id)
        return {r["stage_name"]: self.city_dir / r["output_directory"] for r in rows}

    def validate_run(
        self,
        reference_dir: Path,
        run_id: str | None = None,
        stages: list[str] | None = None,
    ) -> list[StageParity]:
        """Validate a stored run against ``reference_dir`` via core ``parity``.

        Args:
            reference_dir: Directory with ``<stage>/<file>.parquet`` reference outputs.
            run_id: The run to validate; defaults to the most recent run with outputs.
            stages: Optional stage/case filter passed through to ``validate_result``.

        Returns:
            One :class:`bikescore_bna.parity.StageParity` per case, in pipeline order.
        """
        from bikescore_bna import ScoreResult
        from bikescore_bna.city import load_city
        from bikescore_bna.deviations import KNOWN_DEVIATIONS
        from bikescore_bna.parity import validate_result

        stage_dirs = self.resolve_run_stage_dirs(run_id)
        result = ScoreResult(stage_dirs=stage_dirs, workdir=self.city_dir)
        city = load_city(self.city_dir).slug
        return validate_result(
            result,
            reference_dir,
            city=city,
            stages=stages,
            deviations=KNOWN_DEVIATIONS,
        )
