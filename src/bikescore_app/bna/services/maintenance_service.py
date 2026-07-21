"""Maintenance service: GC, integrity checks, and per-stage determinism verify.

GC and integrity operate directly on the run store (+ dataset store for data-file
availability). ``verify_stage`` is re-pointed onto the engine's shared ``run_stage``
primitive: it recomputes one cached stage from the same inputs into a fresh directory
and compares semantically (float-tolerant) — never overwriting a passing output.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from bikescore_app.bna.dataset_store import create_dataset_schema
from bikescore_app.engine.db import create_schema, get_connection

if TYPE_CHECKING:
    from bikescore_app.engine.plugin import Algorithm

# Tolerance for verify's semantic output comparison. Hashes are input-addressed and
# never depend on output bytes, so legitimate ~1e-10 float round-off must not trip the
# alarm — only a genuine divergence (un-bumped version, BLAS drift, corruption) should.
VERIFY_TOLERANCE = 1e-6


class StageNotInRunError(RuntimeError):
    """No cached computation of the requested stage was found to verify."""


@dataclass
class VerifyReport:
    stage: str
    run_id: str
    status: str  # "match" | "differ" | "restored"
    cached_hash: str
    file_diffs: list[dict] = field(default_factory=list)
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status in ("match", "restored")


@dataclass
class GCSummary:
    stages_removed: int
    dirs_removed: int
    bytes_reclaimed: int


@dataclass
class IntegrityReport:
    broken_runs: list[str] = field(default_factory=list)
    orphaned_stages: list[str] = field(default_factory=list)
    unavailable_datasets: list[str] = field(default_factory=list)
    corrupt_output_dirs: list[str] = field(default_factory=list)


class MaintenanceService:
    def __init__(self, city_dir: Path, algorithm: Algorithm | None = None) -> None:
        self.city_dir = Path(city_dir)
        self.db_path = self.city_dir / ".bikescore" / "metadata.db"
        if algorithm is None:
            from bikescore_app.bna.algorithm import active_algorithm

            algorithm = active_algorithm()
        self.algorithm = algorithm

    def _conn(self) -> sqlite3.Connection:
        create_schema(self.db_path)
        create_dataset_schema(self.db_path)
        return get_connection(self.db_path)

    def gc(self, dry_run: bool = False) -> GCSummary:
        """Remove computed_stages not referenced by any run_stages row.

        NEVER deletes stages referenced by any run_stages row.
        """
        conn = self._conn()
        try:
            live_hashes = {
                r["stage_hash"]
                for r in conn.execute("SELECT DISTINCT stage_hash FROM run_stages").fetchall()
            }
            orphans = conn.execute(
                "SELECT stage_hash, output_directory FROM computed_stages"
            ).fetchall()
            orphans = [r for r in orphans if r["stage_hash"] not in live_hashes]

            if dry_run:
                return GCSummary(
                    stages_removed=len(orphans),
                    dirs_removed=len(orphans),
                    bytes_reclaimed=0,
                )

            stages_removed = 0
            dirs_removed = 0
            bytes_reclaimed = 0

            for row in orphans:
                out_path = self.city_dir / row["output_directory"]
                if out_path.exists():
                    try:
                        size = sum(
                            f.stat().st_size for f in out_path.rglob("*") if f.is_file()
                        )
                        bytes_reclaimed += size
                        shutil.rmtree(out_path, ignore_errors=True)
                        dirs_removed += 1
                    except OSError:
                        pass

                conn.execute(
                    "DELETE FROM computed_stages WHERE stage_hash = ?",
                    (row["stage_hash"],),
                )
                stages_removed += 1

            conn.commit()
        finally:
            conn.close()

        return GCSummary(
            stages_removed=stages_removed,
            dirs_removed=dirs_removed,
            bytes_reclaimed=bytes_reclaimed,
        )

    def integrity_check(self, fix: bool = False) -> IntegrityReport:
        """Cross-check run/stage/dataset references; optionally annotate broken rows."""
        conn = self._conn()
        try:
            all_runs = conn.execute("SELECT * FROM run_manifests").fetchall()
            all_computed = {
                r["stage_hash"]: dict(r)
                for r in conn.execute("SELECT * FROM computed_stages").fetchall()
            }
            all_run_stages = conn.execute("SELECT * FROM run_stages").fetchall()
            all_data_files = conn.execute("SELECT * FROM data_files").fetchall()
        finally:
            conn.close()

        run_stages_map: dict[str, list[str]] = {}
        run_hashes_map: dict[str, list[str]] = {}
        for rs in all_run_stages:
            rid = rs["run_id"]
            run_stages_map.setdefault(rid, []).append(rs["stage_name"])
            run_hashes_map.setdefault(rid, []).append(rs["stage_hash"])

        live_hashes = {rs["stage_hash"] for rs in all_run_stages}

        broken_runs: list[str] = []
        corrupt_output_dirs: list[str] = []

        for run_row in all_runs:
            run_id = run_row["run_id"]
            status = run_row["status"]
            stage_hashes = run_hashes_map.get(run_id, [])

            missing_hashes = [h for h in stage_hashes if h not in all_computed]
            if missing_hashes:
                if status == "failed":
                    present_hashes = [h for h in stage_hashes if h in all_computed]
                    unexpected = [
                        h for h in missing_hashes
                        if stage_hashes.index(h) < len(present_hashes)
                    ]
                    if unexpected:
                        broken_runs.append(run_id)
                else:
                    broken_runs.append(run_id)

            if status not in ("failed",):
                for h in stage_hashes:
                    cs = all_computed.get(h)
                    if cs is None:
                        continue
                    out_path = self.city_dir / cs["output_directory"]
                    if not out_path.exists():
                        corrupt_output_dirs.append(h)

        orphaned_stages = [h for h in all_computed if h not in live_hashes]

        unavailable_datasets: list[str] = []
        for df_row in all_data_files:
            if not df_row["source_available"]:
                continue
            local_path = self.city_dir / df_row["local_file_path"]
            if not local_path.exists():
                unavailable_datasets.append(df_row["file_id"])

        if fix:
            conn = self._conn()
            try:
                for run_id in broken_runs:
                    conn.execute(
                        """UPDATE run_manifests
                              SET error_message = 'integrity: missing stage output'
                            WHERE run_id = ?""",
                        (run_id,),
                    )
                for file_id in unavailable_datasets:
                    conn.execute(
                        "UPDATE data_files SET source_available = 0 WHERE file_id = ?",
                        (file_id,),
                    )
                conn.commit()
            finally:
                conn.close()

        return IntegrityReport(
            broken_runs=broken_runs,
            orphaned_stages=orphaned_stages,
            unavailable_datasets=unavailable_datasets,
            corrupt_output_dirs=corrupt_output_dirs,
        )

    # ── verify (there is no "force" — only verify) ─────────────────────────────

    def verify_stage(self, stage: str, run_id: str | None = None) -> VerifyReport:
        """Determinism / integrity check for one cached stage.

        Recomputes ``stage`` from the same inputs (via the engine's ``run_stage``
        primitive) into a fresh directory and compares semantically with tolerance:
        a missing cached output is **restored**; a present one within tolerance is a
        **match**; beyond tolerance is a **differ** (the hash is lying). A "differ"
        never overwrites the cached output.
        """
        from bikescore import run_stage

        from bikescore_app.bna.config_resolver import resolve_config
        from bikescore_app.bna.services.dataset_service import DatasetService
        from bikescore_app.engine.dag import stage_map

        stages = stage_map(self.algorithm.pipeline)
        if stage not in stages:
            raise StageNotInRunError(f"unknown stage '{stage}'")
        stage_spec = stages[stage]

        conn = self._conn()
        try:
            if run_id is None:
                row = conn.execute(
                    """
                    SELECT rm.run_id
                      FROM run_stages rs
                      JOIN run_manifests rm ON rs.run_id = rm.run_id
                     WHERE rs.stage_name = ?
                     ORDER BY rm.created_at DESC
                     LIMIT 1
                    """,
                    (stage,),
                ).fetchone()
                if row is None:
                    raise StageNotInRunError(
                        f"no run contains stage '{stage}' — run it first"
                    )
                run_id = row["run_id"]

            target = conn.execute(
                """
                SELECT cs.stage_hash, cs.output_directory
                  FROM run_stages rs
                  JOIN computed_stages cs ON rs.stage_hash = cs.stage_hash
                 WHERE rs.run_id = ? AND rs.stage_name = ?
                """,
                (run_id, stage),
            ).fetchone()
            if target is None:
                raise StageNotInRunError(f"stage '{stage}' is not part of run {run_id}")
            cached_hash = target["stage_hash"]
            cached_dir = self.city_dir / target["output_directory"]

            run_manifest_row = conn.execute(
                "SELECT config_snapshot FROM run_manifests WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            snapshot = json.loads(run_manifest_row["config_snapshot"]) if run_manifest_row else {}

            resolved_output_dirs: dict[str, Path] = {}
            for rs in conn.execute(
                """
                SELECT rs.stage_name, cs.output_directory
                  FROM run_stages rs
                  JOIN computed_stages cs ON rs.stage_hash = cs.stage_hash
                 WHERE rs.run_id = ?
                """,
                (run_id,),
            ).fetchall():
                resolved_output_dirs[rs["stage_name"]] = self.city_dir / rs["output_directory"]
        finally:
            conn.close()

        assert run_id is not None  # resolved above (given, or looked up from the store)

        config, _ = resolve_config(
            self.city_dir,
            run_scenarios=snapshot.get("scenarios"),
            run_set=snapshot.get("set"),
        )

        ds = DatasetService(self.city_dir)
        dataset_id = snapshot.get("dataset")
        dataset_paths = ds.resolve_dataset_paths(dataset_id) if dataset_id else {}

        upstream_dirs = {dep: resolved_output_dirs[dep] for dep in stage_spec.depends_on}
        cached_present = cached_dir.exists() and any(cached_dir.iterdir())

        fresh_rel = f"outputs/{stage}/{cached_hash}-verify{uuid4().hex[:8]}/"
        fresh_dir = self.city_dir / fresh_rel
        fresh_dir.mkdir(parents=True, exist_ok=True)
        run_stage(stage_spec, upstream_dirs, dataset_paths, fresh_dir, config)

        if not cached_present:
            conn = self._conn()
            try:
                conn.execute(
                    "UPDATE computed_stages SET output_directory = ? WHERE stage_hash = ?",
                    (fresh_rel, cached_hash),
                )
                conn.commit()
            finally:
                conn.close()
            if cached_dir.exists() and cached_dir.resolve() != fresh_dir.resolve():
                shutil.rmtree(cached_dir, ignore_errors=True)
            return VerifyReport(
                stage=stage,
                run_id=run_id,
                status="restored",
                cached_hash=cached_hash,
                message=f"cached output was missing — recomputed and restored to {fresh_rel}",
            )

        file_diffs = _compare_output_dirs(cached_dir, fresh_dir, VERIFY_TOLERANCE)
        shutil.rmtree(fresh_dir, ignore_errors=True)

        if not file_diffs:
            return VerifyReport(
                stage=stage,
                run_id=run_id,
                status="match",
                cached_hash=cached_hash,
                message="recomputed output matches cache within tolerance",
            )
        return VerifyReport(
            stage=stage,
            run_id=run_id,
            status="differ",
            cached_hash=cached_hash,
            file_diffs=file_diffs,
            message=(
                "recomputed output differs from cached hash beyond tolerance — "
                "non-determinism, env/dependency drift, or a missing version bump"
            ),
        )


def _compare_output_dirs(
    cached_dir: Path, fresh_dir: Path, tolerance: float
) -> list[dict]:
    """Compare two stage output dirs semantically (empty == match within tolerance)."""
    import pandas as pd
    from bikescore.validation import compare_dataframes

    diffs: list[dict] = []
    cached_files = {f.name for f in cached_dir.iterdir() if f.is_file()}
    fresh_files = {f.name for f in fresh_dir.iterdir() if f.is_file()}

    for missing in sorted(cached_files - fresh_files):
        diffs.append({"file": missing, "issue": "missing in recompute"})
    for extra in sorted(fresh_files - cached_files):
        diffs.append({"file": extra, "issue": "unexpected in recompute"})

    for name in sorted(cached_files & fresh_files):
        if name.endswith(".parquet"):
            try:
                cdf = pd.read_parquet(cached_dir / name)
                fdf = pd.read_parquet(fresh_dir / name)
            except Exception as exc:  # unreadable parquet is itself a divergence
                diffs.append({"file": name, "issue": f"unreadable: {exc}"})
                continue
            drop = [
                c for c in cdf.columns
                if cdf[c].dtype == object and bool(cdf[c].map(lambda v: hasattr(v, "geom_type")).any())
            ]
            cdf = cdf.drop(columns=drop, errors="ignore")
            fdf = fdf.drop(columns=[c for c in drop if c in fdf.columns], errors="ignore")
            report = compare_dataframes(
                fdf, cdf, stage=name, city="verify",
                key_col="__verify_positional__", tolerance=tolerance,
            )
            if not report.passed:
                for col, cd in report.column_diffs.items():
                    if not cd.passed:
                        diffs.append({
                            "file": name, "column": col,
                            "n_differ": cd.n_differ,
                            "max_diff": cd.max_diff,
                        })
                if report.rows_only_computed or report.rows_only_reference:
                    diffs.append({
                        "file": name,
                        "issue": (f"row count differs: fresh={report.n_computed} "
                                  f"cached={report.n_reference}"),
                    })
        else:
            c_size = (cached_dir / name).stat().st_size
            f_size = (fresh_dir / name).stat().st_size
            if c_size != f_size:
                diffs.append({
                    "file": name,
                    "issue": f"size differs: fresh={f_size} cached={c_size}",
                })

    return diffs
