"""Dry-run planner: decides reuse vs compute for each stage of a run.

Reuse is **content-addressed** (index §2.1): for each stage we compute its expected
hash — ``version`` + upstream stage hashes + dataset content hashes + the stage's
config-slice — and consult ``computed_stages``. A hit whose output dir still exists is
reused regardless of which run produced it; a miss, or any upstream being recomputed,
forces a compute. There is no base run and no lookback chain.

The config-slice comes through the injected ``slice_config(config, stage_name)`` hook
(the plugin record) so the planner never names a concrete config type — it treats the
config as opaque and the slice as a plain serializable dict.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from bikescore_app.engine.dag import StageMap
from bikescore_app.engine.db import get_connection
from bikescore_app.engine.hashing import compute_stage_hash

if TYPE_CHECKING:
    from bikescore import StageSpec

# ``slice_config(config, stage_name) -> serializable dict`` (the plugin record hook).
SliceConfig = Callable[[Any, str], dict]


class UpstreamNotCachedError(RuntimeError):
    """A required upstream (ancestor) stage of a partial run is not in the cache."""


@dataclass
class StagePlan:
    stage_name: str
    action: Literal["compute", "reuse", "skip"]
    reason: str
    existing_hash: str | None = None


def expected_stage_hash(
    stage: StageSpec,
    config: Any,
    slice_config: SliceConfig,
    upstream_hashes: list[str],
    dataset_content_hashes: list[str],
) -> str:
    """Compute the content-addressed hash of one stage from its declared contract."""
    param_snapshot = slice_config(config, stage.name)
    input_hashes = upstream_hashes + dataset_content_hashes
    return compute_stage_hash(stage.name, stage.version, input_hashes, param_snapshot)


def plan_run(
    stages: StageMap,
    stage_order: list[str],
    config: Any,
    slice_config: SliceConfig,
    dataset_content_hashes: dict[str, str],
    db_path: Path,
    workspace_dir: Path,
    compute_window: set[str] | None = None,
) -> list[StagePlan]:
    """For each stage in topological order, decide: compute or reuse.

    Args:
        stages: The ``{name: StageSpec}`` lookup.
        stage_order: The *active* stage names in topological order — the requested
            ``--from/--to`` window plus the full ancestor closure of that window.
            Every stage here gets a hash resolved and a plan entry.
        config: The opaque effective config (hashed per stage via ``slice_config``).
        slice_config: The plugin record's per-stage config-slice hook.
        dataset_content_hashes: role -> content_hash for the run's dataset inputs.
        db_path: Path to the run store's metadata.db.
        workspace_dir: Root the ``output_directory`` column is relative to (used to
            confirm a cached stage's output still exists on disk).
        compute_window: Stage names eligible to compute (the ``--from/--to`` window).
            ``None`` means every stage in ``stage_order`` is eligible. Stages outside
            the window are ancestors that must be reused — a cache miss raises
            ``UpstreamNotCachedError``.

    Returns:
        A ``StagePlan`` per stage, in ``stage_order``.
    """
    window = set(stage_order) if compute_window is None else set(compute_window)

    # resolved_hashes tracks the expected hash for each stage as we walk in order;
    # downstream stages read these to build their own input hashes.
    resolved_hashes: dict[str, str] = {}
    # Stage names decided "compute" (for upstream-changed cascade detection).
    compute_set: set[str] = set()

    plans: list[StagePlan] = []

    conn = get_connection(db_path)
    try:
        for stage_name in stage_order:
            if stage_name not in stages:
                continue
            stage = stages[stage_name]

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

            expected_hash = expected_stage_hash(
                stage, config, slice_config, upstream_hashes, stage_dataset_hashes
            )
            resolved_hashes[stage_name] = expected_hash

            row = conn.execute(
                "SELECT output_directory FROM computed_stages WHERE stage_hash = ?",
                (expected_hash,),
            ).fetchone()
            cached = row is not None and (workspace_dir / row["output_directory"]).exists()

            # ── Ancestor of a partial window: must reuse from the cache ───────
            if stage_name not in window:
                if not cached:
                    raise UpstreamNotCachedError(
                        f"upstream '{stage_name}' not cached — run it first"
                    )
                plans.append(StagePlan(
                    stage_name=stage_name,
                    action="reuse",
                    reason=f"upstream cache hit (hash: {expected_hash})",
                    existing_hash=expected_hash,
                ))
                continue

            # ── Upstream recomputed → cascade ────────────────────────────────
            if any(dep in compute_set for dep in stage.depends_on):
                compute_set.add(stage_name)
                plans.append(StagePlan(
                    stage_name=stage_name,
                    action="compute",
                    reason="upstream recomputed",
                ))
                continue

            # ── Content-addressed reuse ──────────────────────────────────────
            if cached and stage.cacheable:
                plans.append(StagePlan(
                    stage_name=stage_name,
                    action="reuse",
                    reason=f"cache hit (hash: {expected_hash})",
                    existing_hash=expected_hash,
                ))
                continue

            compute_set.add(stage_name)
            reason = (
                "stage not cacheable — always recomputes"
                if not stage.cacheable
                else "new stage (no prior computation)"
            )
            plans.append(StagePlan(
                stage_name=stage_name,
                action="compute",
                reason=reason,
            ))
    finally:
        conn.close()

    return plans
