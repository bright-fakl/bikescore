"""``PipelineEngine`` — content-addressed stage execution over the run store.

This is ``score_city`` (core) *plus* a system of record: SQLite recording, content-
addressed hashing, and cross-run reuse. For each stage the planner computes an expected
hash and reuses any matching ``computed_stages`` row whose output still exists;
otherwise the stage computes. A partial ``--from/--to`` run still yields a complete
stage matrix — ancestors it does not compute are pulled from the content store by their
expected hash (or it errors via ``UpstreamNotCachedError``).

**Domain-free.** The engine consumes only the injected :class:`Algorithm` plugin record
(``pipeline`` / ``build_config`` / ``slice_config`` / ``input_provider``), the generic
``StageSpec`` contract, and an **opaque** config it never names. It reuses core's
``run_stage`` primitive to assemble each stage's inputs and invoke it — it does *not*
re-implement input-path assembly, so the core and app execution paths cannot drift
(index §7.1). Resolving ``dataset_paths`` (role -> file on disk) is the caller's job;
in the app that resolution is ``file_id -> path`` via the dataset service (Phase 38j).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from bikescore import run_stage

from bikescore_app.engine.dag import ancestors, stage_map, topological_order
from bikescore_app.engine.db import create_schema, get_connection
from bikescore_app.engine.hashing import canonical_param_snapshot, file_content_hash
from bikescore_app.engine.models import new_ulid
from bikescore_app.engine.planner import (
    StagePlan,
    expected_stage_hash,
    plan_run,
)

if TYPE_CHECKING:
    from bikescore_app.engine.plugin import Algorithm


class MissingDatasetInputError(RuntimeError):
    """A stage requires a dataset role the supplied ``dataset_paths`` doesn't provide."""


class NoStagesComputeError(RuntimeError):
    """Every stage in a full run would be reused — nothing to compute."""


class DuplicateRunNameError(RuntimeError):
    """A run with the given name already exists in the city."""


class RunExecutionError(RuntimeError):
    """Raised when ``execute_run`` fails; carries the run_id."""

    def __init__(self, message: str, run_id: str) -> None:
        super().__init__(message)
        self.run_id = run_id


@dataclass
class RunPlanState:
    """Resolved planning state needed to execute the compute stages of a run."""

    plans: list[StagePlan]
    config: Any
    dataset_paths: dict[str, Path]
    dataset_content_hashes: dict[str, str]
    resolved_hashes: dict[str, str] = field(default_factory=dict)
    resolved_output_dirs: dict[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class RunResult:
    """What a completed engine run produced.

    Attributes:
        run_id: The ULID recorded in ``run_manifests``.
        stage_dirs: Maps every stage in the run (computed or reused) to its absolute
            output directory. Read final outputs from ``stage_dirs["scores"]`` etc.
    """

    run_id: str
    stage_dirs: dict[str, Path]


class PipelineEngine:
    """Runs an :class:`Algorithm`'s pipeline into a workspace with a run store."""

    def __init__(self, workspace_dir: Path, algorithm: Algorithm) -> None:
        self.workspace_dir = Path(workspace_dir)
        self.algorithm = algorithm
        self.stages = stage_map(algorithm.pipeline)
        self.db_path = self.workspace_dir / ".bikescore" / "metadata.db"
        create_schema(self.db_path)

    # ── Public API ────────────────────────────────────────────────────────────

    def run(
        self,
        config: Any,
        dataset_paths: dict[str, Path],
        *,
        city_slug: str,
        run_name: str | None = None,
        from_stage: str | None = None,
        to_stage: str | None = None,
        tags: list[str] | None = None,
        config_snapshot: dict | None = None,
        on_stage_start: Callable[[str], None] | None = None,
        on_stage_complete: Callable[[str, dict], None] | None = None,
    ) -> RunResult:
        """Plan and execute a run synchronously; returns the run id + stage dirs.

        Raises ``RunExecutionError`` on the first stage failure (the run is marked
        ``failed`` in the store before the error propagates).
        """
        run_id, state = self.prepare_run(
            config,
            dataset_paths,
            city_slug=city_slug,
            run_name=run_name,
            from_stage=from_stage,
            to_stage=to_stage,
            tags=tags,
            config_snapshot=config_snapshot,
        )
        try:
            self.execute_run(
                run_id,
                state,
                on_stage_start=on_stage_start,
                on_stage_complete=on_stage_complete,
            )
        except Exception as exc:
            raise RunExecutionError(str(exc), run_id=run_id) from exc
        return RunResult(run_id=run_id, stage_dirs=dict(state.resolved_output_dirs))

    def prepare_run(
        self,
        config: Any,
        dataset_paths: dict[str, Path],
        *,
        city_slug: str,
        run_name: str | None = None,
        from_stage: str | None = None,
        to_stage: str | None = None,
        tags: list[str] | None = None,
        config_snapshot: dict | None = None,
    ) -> tuple[str, RunPlanState]:
        """Plan a run and write its manifest (status='running'). Fast, synchronous.

        Returns ``(run_id, RunPlanState)`` — pass both to :meth:`execute_run` to run the
        compute stages (e.g. in a background thread).
        """
        # The ``--from/--to`` window, plus its full ancestor closure: the active DAG
        # for this run. Ancestors outside the window are resolved by content hash
        # (reuse) so the run records a complete stage matrix.
        window = topological_order(self.stages, from_stage=from_stage, to_stage=to_stage)
        window_set = set(window)
        active: set[str] = set(window)
        for s in window:
            active |= ancestors(self.stages, s)
        stage_order = [s for s in topological_order(self.stages) if s in active]

        # Content-hash the dataset inputs once, up front.
        dataset_content_hashes = {
            role: file_content_hash(path) for role, path in dataset_paths.items()
        }

        plans = plan_run(
            stages=self.stages,
            stage_order=stage_order,
            config=config,
            slice_config=self.algorithm.slice_config,
            dataset_content_hashes=dataset_content_hashes,
            db_path=self.db_path,
            workspace_dir=self.workspace_dir,
            compute_window=window_set,
        )

        # Only raise for full, unrestricted runs: a --from/--to run deliberately
        # targeted specific stages, so let it proceed even if all are cached.
        if from_stage is None and to_stage is None:
            if not any(p.action == "compute" for p in plans):
                raise NoStagesComputeError(
                    "All stages are already cached with the same inputs and config — "
                    "nothing to compute. Change the config or use --from/--to to force "
                    "a specific stage."
                )

        run_id = new_ulid()
        now_iso = datetime.now(UTC).isoformat()

        conn = get_connection(self.db_path)
        try:
            if run_name is not None:
                row = conn.execute(
                    "SELECT 1 FROM run_manifests WHERE city_slug = ? AND name = ?",
                    (city_slug, run_name),
                ).fetchone()
                if row is not None:
                    raise DuplicateRunNameError(
                        f"A run named '{run_name}' already exists in city '{city_slug}'."
                    )

            conn.execute(
                """
                INSERT INTO run_manifests
                    (run_id, city_slug, name, status, config_snapshot,
                     created_at, protected, tags)
                VALUES (?, ?, ?, 'pending', ?, ?, 0, ?)
                """,
                (
                    run_id,
                    city_slug,
                    run_name,
                    json.dumps(config_snapshot or {}),
                    now_iso,
                    json.dumps(tags or []),
                ),
            )
            conn.commit()

            # Write reuse run_stages rows (content-addressed) and resolve their dirs.
            resolved_hashes: dict[str, str] = {}
            resolved_output_dirs: dict[str, Path] = {}
            for plan in plans:
                if plan.action != "reuse" or plan.existing_hash is None:
                    continue
                out_row = conn.execute(
                    "SELECT output_directory FROM computed_stages WHERE stage_hash = ?",
                    (plan.existing_hash,),
                ).fetchone()
                if out_row is None:
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO run_stages
                        (run_id, stage_name, stage_hash, computed_here)
                    VALUES (?, ?, ?, 0)
                    """,
                    (run_id, plan.stage_name, plan.existing_hash),
                )
                resolved_hashes[plan.stage_name] = plan.existing_hash
                resolved_output_dirs[plan.stage_name] = (
                    self.workspace_dir / out_row["output_directory"]
                )
            conn.commit()

            conn.execute(
                "UPDATE run_manifests SET status = 'running' WHERE run_id = ?",
                (run_id,),
            )
            conn.commit()
        finally:
            conn.close()

        state = RunPlanState(
            plans=plans,
            config=config,
            dataset_paths=dataset_paths,
            dataset_content_hashes=dataset_content_hashes,
            resolved_hashes=resolved_hashes,
            resolved_output_dirs=resolved_output_dirs,
        )
        return run_id, state

    def execute_run(
        self,
        run_id: str,
        state: RunPlanState,
        on_stage_start: Callable[[str], None] | None = None,
        on_stage_complete: Callable[[str, dict], None] | None = None,
    ) -> None:
        """Execute the 'compute' stages of a plan produced by :meth:`prepare_run`.

        Writes ``run_manifests.status='complete'/'failed'`` on completion. Safe to call
        from a background thread — opens its own database connection.
        """
        plans = state.plans
        config = state.config
        dataset_paths = state.dataset_paths
        dataset_content_hashes = state.dataset_content_hashes
        resolved_hashes = state.resolved_hashes
        resolved_output_dirs = state.resolved_output_dirs

        conn = get_connection(self.db_path)
        try:
            for plan in plans:
                if plan.action != "compute":
                    continue

                stage = self.stages[plan.stage_name]

                missing = [src for src in stage.dataset_inputs if src not in dataset_paths]
                if missing:
                    raise MissingDatasetInputError(
                        f"Stage '{plan.stage_name}' requires dataset input(s) {missing} "
                        f"but they were not supplied."
                    )

                if on_stage_start is not None:
                    on_stage_start(plan.stage_name)

                # Re-derive the hash with resolved upstream hashes (not dir names) —
                # same formula the planner used.
                upstream_hashes = [
                    resolved_hashes[dep]
                    for dep in stage.depends_on
                    if dep in resolved_hashes
                ]
                stage_dataset_hashes = [
                    dataset_content_hashes[src]
                    for src in stage.dataset_inputs
                    if src in dataset_content_hashes
                ]
                stage_hash = expected_stage_hash(
                    stage, config, self.algorithm.slice_config,
                    upstream_hashes, stage_dataset_hashes,
                )

                out_rel = self._output_dir_relative(plan.stage_name, stage_hash)
                out_abs = self.workspace_dir / out_rel
                out_abs.mkdir(parents=True, exist_ok=True)

                upstream_dirs = {
                    dep: resolved_output_dirs[dep] for dep in stage.depends_on
                }

                t0 = time.monotonic()
                # The shared core primitive assembles input_paths and invokes the stage
                # — the app never re-implements that assembly (index §7.1).
                run_stage(stage, upstream_dirs, dataset_paths, out_abs, config)
                execution_time_ms = int((time.monotonic() - t0) * 1000)

                input_hashes_all = sorted(upstream_hashes + stage_dataset_hashes)
                param_snapshot = self.algorithm.slice_config(config, stage.name)
                computed_at = datetime.now(UTC).isoformat()

                with conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO computed_stages
                            (stage_hash, stage_name, stage_version, param_snapshot,
                             input_hashes, output_directory, output_summary,
                             computed_at, execution_time_ms)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            stage_hash,
                            plan.stage_name,
                            stage.version,
                            canonical_param_snapshot(param_snapshot),
                            json.dumps(input_hashes_all),
                            out_rel,
                            None,
                            computed_at,
                            execution_time_ms,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO run_stages
                            (run_id, stage_name, stage_hash, computed_here)
                        VALUES (?, ?, ?, 1)
                        """,
                        (run_id, plan.stage_name, stage_hash),
                    )

                resolved_hashes[plan.stage_name] = stage_hash
                resolved_output_dirs[plan.stage_name] = out_abs

                if on_stage_complete is not None:
                    on_stage_complete(plan.stage_name, {})

            conn.execute(
                "UPDATE run_manifests SET status='complete', completed_at=? WHERE run_id=?",
                (datetime.now(UTC).isoformat(), run_id),
            )
            conn.commit()

        except Exception as exc:
            conn.execute(
                "UPDATE run_manifests SET status='failed', error_message=? WHERE run_id=?",
                (str(exc), run_id),
            )
            conn.commit()
            conn.close()
            raise
        else:
            conn.close()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _output_dir_relative(self, stage_name: str, stage_hash: str) -> str:
        """Return the content-addressed relative path ``outputs/<stage>/<hash>/``.

        Keyed purely on the stage hash (no timestamp): two computations with the same
        hash resolve to the same directory, so the cache dedups naturally and a re-run
        that recomputes an unchanged stage overwrites identical bytes.
        """
        return f"outputs/{stage_name}/{stage_hash}/"
