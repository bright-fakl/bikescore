"""Run service — run lifecycle + the run-orchestration seam over the engine.

The domain-free engine (``engine.PipelineEngine``) records + reuses stages but knows
nothing about scenarios, city config, or datasets. This service is the BNA shell that
ties them together: it resolves the effective config (``bna.config_resolver``), gates it
through ``BNAConfig.validate(runtime=True)`` (the run-prep chokepoint, Phase 35i),
resolves the active dataset to ``{role: path}``, drives the engine, and records the
``run_datasets`` link. Read/mutation queries (list/get/delete/protect/tag/compare) run
directly over the run store.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from bikescore_app.bna.config_resolver import effective_stage_params, resolve_config
from bikescore_app.bna.dataset_store import create_dataset_schema
from bikescore_app.bna.models import RunDataset
from bikescore_app.bna.run_names import generate_run_name
from bikescore_app.engine.dag import stage_map, topological_order
from bikescore_app.engine.db import create_schema, get_connection
from bikescore_app.engine.engine import PipelineEngine, RunPlanState, RunResult
from bikescore_app.engine.models import RunManifest, RunStage

if TYPE_CHECKING:
    from bikescore_app.engine.planner import StagePlan
    from bikescore_app.engine.plugin import Algorithm


class RunNotFoundError(KeyError): ...
class RunNotActiveError(RuntimeError): ...
class RunProtectedError(RuntimeError): ...


def _validate_config(config: Any) -> None:
    """Run the effective-config gate at run-prep (Phase 35i chokepoint).

    ``BNAConfig.validate(runtime=True)`` runs the cheap cross-field checks (scoring
    weights sum, intersection-attribute completeness) and then the DSL producer/consumer
    + required-variable checks. The latter live in ``bikescore.decision.analysis``, a
    subpackage the core does not yet ship (a core follow-up); when it is absent, the
    earlier checks have already run — skip only the unavailable ones rather than fail the
    run. Once core ships ``decision.analysis`` this simply performs the full validation.
    """
    try:
        config.validate(runtime=True)
    except ModuleNotFoundError as exc:
        if "bikescore.decision.analysis" not in str(exc):
            raise


class RunService:
    def __init__(self, city_dir: Path, algorithm: Algorithm | None = None) -> None:
        self.city_dir = Path(city_dir)
        self.db_path = self.city_dir / ".bikescore" / "metadata.db"
        if algorithm is None:
            from bikescore_app.bna.algorithm import active_algorithm

            algorithm = active_algorithm()
        self.algorithm = algorithm

    def _conn(self) -> sqlite3.Connection:
        if not self.db_path.exists():
            create_schema(self.db_path)
        return get_connection(self.db_path)

    def _engine(self) -> PipelineEngine:
        return PipelineEngine(self.city_dir, self.algorithm)

    def _all_stage_names(self) -> list[str]:
        return topological_order(stage_map(self.algorithm.pipeline))

    def _city_slug(self) -> str:
        from bikescore.city import load_city

        return load_city(self.city_dir).slug

    # ── Read ──────────────────────────────────────────────────────────────────

    def list_runs(
        self,
        status: str | None = None,
        tag: str | None = None,
        dataset_id: str | None = None,
    ) -> list[RunManifest]:
        """Return runs newest first. Filters are ANDed."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM run_manifests ORDER BY created_at DESC"
            ).fetchall()
        finally:
            conn.close()

        results = [RunManifest.from_db_row(dict(r)) for r in rows]

        if status is not None:
            results = [r for r in results if r.status == status]
        if tag is not None:
            results = [r for r in results if tag in r.tags]
        if dataset_id is not None:
            create_dataset_schema(self.db_path)
            conn = self._conn()
            try:
                matching = {
                    row["run_id"]
                    for row in conn.execute(
                        "SELECT run_id FROM run_datasets WHERE dataset_id = ?",
                        (dataset_id,),
                    ).fetchall()
                }
            finally:
                conn.close()
            results = [r for r in results if r.run_id in matching]

        return results

    def get_run(self, run_id: str) -> RunManifest:
        """Raises RunNotFoundError if missing."""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM run_manifests WHERE run_id = ?", (run_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise RunNotFoundError(run_id)
        return RunManifest.from_db_row(dict(row))

    def get_run_stages(self, run_id: str) -> list[RunStage]:
        """All run_stages rows for this run."""
        self.get_run(run_id)
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM run_stages WHERE run_id = ?", (run_id,)
            ).fetchall()
        finally:
            conn.close()
        return [RunStage.from_db_row(dict(r)) for r in rows]

    def compare_runs(self, run_id_a: str, run_id_b: str) -> dict[str, Any]:
        """Compare effective-config snapshots and stage hashes between two runs."""
        run_a = self.get_run(run_id_a)
        run_b = self.get_run(run_id_b)

        params_a = run_a.config_snapshot.get("params", {})
        params_b = run_b.config_snapshot.get("params", {})
        config_diff = []
        for stage in sorted(set(params_a) | set(params_b)):
            sa = params_a.get(stage, {})
            sb = params_b.get(stage, {})
            for key in sorted(set(sa) | set(sb)):
                if sa.get(key) != sb.get(key):
                    config_diff.append({
                        "stage": stage, "param_key": key,
                        "run_a": sa.get(key), "run_b": sb.get(key),
                    })

        conn = self._conn()
        try:
            stages_a = {
                r["stage_name"]: r["stage_hash"]
                for r in conn.execute(
                    "SELECT stage_name, stage_hash FROM run_stages WHERE run_id = ?",
                    (run_id_a,),
                ).fetchall()
            }
            stages_b = {
                r["stage_name"]: r["stage_hash"]
                for r in conn.execute(
                    "SELECT stage_name, stage_hash FROM run_stages WHERE run_id = ?",
                    (run_id_b,),
                ).fetchall()
            }
        finally:
            conn.close()

        all_stages = sorted(set(stages_a) | set(stages_b))
        stage_diff = [
            {
                "stage_name": s,
                "hash_a": stages_a.get(s),
                "hash_b": stages_b.get(s),
                "match": stages_a.get(s) == stages_b.get(s),
            }
            for s in all_stages
        ]

        return {"config_diff": config_diff, "stage_diff": stage_diff}

    # ── Mutations ─────────────────────────────────────────────────────────────

    def get_run_datasets(self, run_id: str) -> list[RunDataset]:
        """All ``run_datasets`` rows recorded for this run (dataset ⇄ source-name links)."""
        create_dataset_schema(self.db_path)
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM run_datasets WHERE run_id = ?", (run_id,)
            ).fetchall()
        finally:
            conn.close()
        return [RunDataset.from_db_row(dict(r)) for r in rows]

    def get_dependents(self, run_id: str) -> list[RunManifest]:
        """Return other runs that reuse a stage this run computed (content-addressed).

        A run "depends on" ``run_id`` when it references, in its own stage matrix, a
        ``stage_hash`` that ``run_id`` computed itself (``computed_here``). Newest first.
        """
        conn = self._conn()
        try:
            computed = [
                r["stage_hash"]
                for r in conn.execute(
                    "SELECT stage_hash FROM run_stages WHERE run_id = ? AND computed_here = 1",
                    (run_id,),
                ).fetchall()
            ]
            if not computed:
                return []
            placeholders = ",".join("?" * len(computed))
            rows = conn.execute(
                f"""SELECT DISTINCT rm.* FROM run_manifests rm
                    JOIN run_stages rs ON rm.run_id = rs.run_id
                    WHERE rs.stage_hash IN ({placeholders}) AND rm.run_id != ?
                    ORDER BY rm.created_at DESC""",
                (*computed, run_id),
            ).fetchall()
        finally:
            conn.close()
        return [RunManifest.from_db_row(dict(r)) for r in rows]

    def stop_run(self, run_id: str) -> None:
        """Set status='failed', error_message='stopped by user'. Only valid if running."""
        manifest = self.get_run(run_id)
        if manifest.status != "running":
            raise RunNotActiveError(
                f"Run {run_id!r} is not running (status={manifest.status!r})"
            )
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE run_manifests
                      SET status = 'failed', error_message = 'stopped by user'
                    WHERE run_id = ?""",
                (run_id,),
            )
            conn.commit()
        finally:
            conn.close()

    def delete_run(self, run_id: str) -> None:
        """Delete a run and its exclusively-referenced computed stages.

        Shared stage outputs (referenced by other runs) are never removed — the
        content-addressed store keeps them alive as long as any run needs them.
        """
        manifest = self.get_run(run_id)
        if manifest.protected:
            raise RunProtectedError(f"Run {run_id!r} is protected; unprotect first")

        create_dataset_schema(self.db_path)
        conn = self._conn()
        try:
            hashes_in_run = {
                r["stage_hash"]
                for r in conn.execute(
                    "SELECT stage_hash FROM run_stages WHERE run_id = ?", (run_id,)
                ).fetchall()
            }

            exclusive_hashes = {
                h for h in hashes_in_run
                if conn.execute(
                    "SELECT COUNT(*) AS n FROM run_stages WHERE stage_hash=? AND run_id!=?",
                    (h, run_id),
                ).fetchone()["n"] == 0
            }

            output_dirs: list[Path] = []
            for h in exclusive_hashes:
                row = conn.execute(
                    "SELECT output_directory FROM computed_stages WHERE stage_hash = ?",
                    (h,),
                ).fetchone()
                if row:
                    output_dirs.append(self.city_dir / row["output_directory"])

            conn.execute("DELETE FROM run_stages WHERE run_id = ?", (run_id,))
            conn.execute("DELETE FROM run_datasets WHERE run_id = ?", (run_id,))
            for h in exclusive_hashes:
                conn.execute("DELETE FROM computed_stages WHERE stage_hash = ?", (h,))
            conn.execute("DELETE FROM run_manifests WHERE run_id = ?", (run_id,))
            conn.commit()
        finally:
            conn.close()

        for out_dir in output_dirs:
            if out_dir.exists():
                shutil.rmtree(out_dir, ignore_errors=True)

    def protect(self, run_id: str) -> None:
        self.get_run(run_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE run_manifests SET protected = 1 WHERE run_id = ?", (run_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def unprotect(self, run_id: str) -> None:
        self.get_run(run_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE run_manifests SET protected = 0 WHERE run_id = ?", (run_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def tag(self, run_id: str, tags: list[str]) -> None:
        """Replace tags (not append)."""
        self.get_run(run_id)
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE run_manifests SET tags = ? WHERE run_id = ?",
                (json.dumps(tags), run_id),
            )
            conn.commit()
        finally:
            conn.close()

    # ── Planning & execution ──────────────────────────────────────────────────

    def plan_run(
        self,
        from_stage: str | None = None,
        until_stage: str | None = None,
        scenarios: list[str] | None = None,
        set_overrides: dict[str, str] | None = None,
        dataset: str | None = None,
    ) -> list[StagePlan]:
        """Dry-run the content-addressed planner for a hypothetical run."""
        from bikescore_app.bna.city_config import load_active_dataset_id
        from bikescore_app.bna.services.dataset_service import (
            DatasetService,
            resolve_active_dataset_inputs,
        )
        from bikescore_app.engine.dag import ancestors
        from bikescore_app.engine.planner import plan_run as _plan_run

        stages = stage_map(self.algorithm.pipeline)
        window = topological_order(stages, from_stage=from_stage, to_stage=until_stage)
        window_set = set(window)
        active: set[str] = set(window)
        for s in window:
            active |= ancestors(stages, s)
        stage_order = [s for s in topological_order(stages) if s in active]

        config, _ = resolve_config(
            self.city_dir, run_scenarios=scenarios, run_set=set_overrides
        )
        ds = DatasetService(self.city_dir)
        active_dataset_id = dataset or load_active_dataset_id(self.city_dir)
        _files, dataset_content_hashes = resolve_active_dataset_inputs(active_dataset_id, ds)

        return _plan_run(
            stages=stages,
            stage_order=stage_order,
            config=config,
            slice_config=self.algorithm.slice_config,
            dataset_content_hashes=dataset_content_hashes,
            db_path=self.db_path,
            workspace_dir=self.city_dir,
            compute_window=window_set,
        )

    def run(
        self,
        scenarios: list[str] | None = None,
        set_overrides: dict[str, str] | None = None,
        dataset: str | None = None,
        run_name: str | None = None,
        from_stage: str | None = None,
        to_stage: str | None = None,
        tags: list[str] | None = None,
        on_stage_start: Callable[[str], None] | None = None,
        on_stage_complete: Callable[[str, dict], None] | None = None,
    ) -> RunResult:
        """Resolve config + dataset, gate via ``validate(runtime=True)``, and run.

        This is the app's run-prep chokepoint: the effective config is validated before
        any dataset resolution or stage execution, so a bad config is rejected without a
        dataset (Phase 35i). Records the ``run_datasets`` link after the engine run.
        """
        from bikescore_app.bna.city_config import load_active_dataset_id
        from bikescore_app.bna.services.dataset_service import DatasetService

        config, _ = resolve_config(
            self.city_dir, run_scenarios=scenarios, run_set=set_overrides
        )
        _validate_config(config)

        ds = DatasetService(self.city_dir)
        active_dataset_id = dataset or load_active_dataset_id(self.city_dir)
        dataset_paths = (
            ds.resolve_dataset_paths(active_dataset_id) if active_dataset_id else {}
        )

        config_snapshot = {
            "scenarios": scenarios,
            "set": set_overrides,
            "dataset": active_dataset_id,
            "params": effective_stage_params(config, self._all_stage_names()),
        }

        city_slug = self._city_slug()
        if run_name is None:
            create_schema(self.db_path)
            conn = self._conn()
            try:
                run_name = generate_run_name(city_slug, conn)
            finally:
                conn.close()

        result = self._engine().run(
            config,
            dataset_paths,
            city_slug=city_slug,
            run_name=run_name,
            from_stage=from_stage,
            to_stage=to_stage,
            tags=tags,
            config_snapshot=config_snapshot,
            on_stage_start=on_stage_start,
            on_stage_complete=on_stage_complete,
        )

        if active_dataset_id is not None:
            create_dataset_schema(self.db_path)
            conn = self._conn()
            try:
                conn.execute(
                    """INSERT OR IGNORE INTO run_datasets (run_id, dataset_id, source_name)
                       VALUES (?, ?, 'default')""",
                    (result.run_id, active_dataset_id),
                )
                conn.commit()
            finally:
                conn.close()

        return result

    def prepare_run(
        self,
        city_slug: str,
        *,
        run_name: str | None = None,
        from_stage: str | None = None,
        to_stage: str | None = None,
        scenarios: list[str] | None = None,
        set_overrides: dict[str, str] | None = None,
        dataset: str | None = None,
        tags: list[str] | None = None,
    ) -> tuple[str, RunPlanState]:
        """Plan a run + write its manifest (status='running'); fast + synchronous.

        The prepare/execute split lets the web return a ``run_id`` immediately and run the
        compute stages in a background thread (Phase 28b). This is the run-prep chokepoint:
        the effective config is resolved + gated via ``validate(runtime=True)`` before any
        dataset resolution, so a bad config is rejected without a dataset (Phase 35i). The
        ``run_datasets`` link is recorded here (the run row exists after prepare).
        """
        from bikescore_app.bna.city_config import load_active_dataset_id
        from bikescore_app.bna.services.dataset_service import DatasetService

        config, _ = resolve_config(
            self.city_dir, run_scenarios=scenarios, run_set=set_overrides
        )
        _validate_config(config)

        ds = DatasetService(self.city_dir)
        active_dataset_id = dataset or load_active_dataset_id(self.city_dir)
        dataset_paths = (
            ds.resolve_dataset_paths(active_dataset_id) if active_dataset_id else {}
        )

        config_snapshot = {
            "scenarios": scenarios,
            "set": set_overrides,
            "dataset": active_dataset_id,
            "params": effective_stage_params(config, self._all_stage_names()),
        }

        if run_name is None:
            create_schema(self.db_path)
            conn = self._conn()
            try:
                run_name = generate_run_name(city_slug, conn)
            finally:
                conn.close()

        run_id, state = self._engine().prepare_run(
            config,
            dataset_paths,
            city_slug=city_slug,
            run_name=run_name,
            from_stage=from_stage,
            to_stage=to_stage,
            tags=tags,
            config_snapshot=config_snapshot,
        )

        if active_dataset_id is not None:
            create_dataset_schema(self.db_path)
            conn = self._conn()
            try:
                conn.execute(
                    """INSERT OR IGNORE INTO run_datasets (run_id, dataset_id, source_name)
                       VALUES (?, ?, 'default')""",
                    (run_id, active_dataset_id),
                )
                conn.commit()
            finally:
                conn.close()

        return run_id, state

    def execute_run(
        self,
        run_id: str,
        state: RunPlanState,
        on_stage_start: Callable[[str], None] | None = None,
        on_stage_complete: Callable[[str, dict], None] | None = None,
    ) -> None:
        """Execute a prepared run's compute stages. Safe to call from a background thread."""
        self._engine().execute_run(
            run_id,
            state,
            on_stage_start=on_stage_start,
            on_stage_complete=on_stage_complete,
        )
