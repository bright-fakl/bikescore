"""DAG structure and live status builder for the BNA pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from bikescore_app.bna.services.run_service import RunService
from bikescore_app.bna.services.stage_service import StageNotFoundError, StageService
from bikescore_app.bna.web.schemas import DagEdge, DagNode, StageStatusInfo
from bikescore_app.bna.web.stage_meta import STAGE_DESCRIPTIONS, STAGE_DISPLAY_DEPENDENCIES

# Display-only dependency map (curated UX view; see stage_meta).
# Dataset is shown as a separate panel outside the DAG, not as a node.
_DAG_DISPLAY_DEPS: dict[str, list[str]] = dict(STAGE_DISPLAY_DEPENDENCIES)


def dag_edges() -> list[DagEdge]:
    """Return all DAG edges for the display graph (includes acquire → parse)."""
    return [
        DagEdge(source=dep, target=stage)
        for stage, deps in _DAG_DISPLAY_DEPS.items()
        for dep in deps
    ]


def read_stage_metrics(project_dir: Path, output_directory: str) -> dict:
    """Read the ``metrics`` dict from a computed stage's ``meta.json``, if present."""
    meta_path = project_dir / output_directory / "meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text()).get("metrics", {})
    except Exception:
        return {}


def build_dag_status(
    project_dir: Path,
    stage_svc: StageService,
    run_svc: RunService,
) -> tuple[list[DagNode], list[DagEdge]]:
    """Overlay live status onto the static DAG structure.

    Args:
        project_dir: Path to ``{project_root}/{slug}``.
        stage_svc: StageService for this city.
        run_svc: RunService for this city.

    Returns:
        (nodes, edges) with status overlaid from the most recent run.
    """
    # Pick the most recent run; prefer one still running.
    active_run = None
    for run in run_svc.list_runs():
        if active_run is None:
            active_run = run
        if run.status == "running":
            active_run = run
            break

    stage_hashes: dict[str, str] = {}
    computed_here: set[str] = set()
    if active_run is not None:
        for rs in run_svc.get_run_stages(active_run.run_id):
            stage_hashes[rs.stage_name] = rs.stage_hash
            if rs.computed_here:
                computed_here.add(rs.stage_name)

    nodes: list[DagNode] = []
    for stage_id, meta in STAGE_DESCRIPTIONS.items():
        stage_hash = stage_hashes.get(stage_id)
        if stage_hash is None:
            status = "not_started"
        elif stage_id in computed_here:
            status = "completed"
        else:
            status = "cache_hit"

        status_info = StageStatusInfo(name=stage_id, status=status, hash=stage_hash)
        if stage_hash is not None:
            try:
                cs = stage_svc.get_stage(stage_hash)
                status_info.metrics = read_stage_metrics(project_dir, cs.output_directory)
            except StageNotFoundError:
                pass

        deps = _DAG_DISPLAY_DEPS.get(stage_id, [])

        nodes.append(
            DagNode(
                id=stage_id,
                label=meta["label"],
                description=meta["description"],
                inputs=meta["inputs"],
                outputs=meta["outputs"],
                dependencies=deps,
                status=status_info,
                version_count=len(stage_svc.list_versions(stage_id)),
                computed_hash=stage_hash,
                is_pinned=False,
                pinned_folder=None,
            )
        )

    return nodes, dag_edges()
