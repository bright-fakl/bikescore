"""Stage version listing: GET /api/cities/{slug}/stages/{stage}/versions."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request

from bikescore_app.bna.services.run_service import RunService
from bikescore_app.bna.services.stage_service import StageService
from bikescore_app.bna.web.routes._helpers import _project_dir
from bikescore_app.bna.web.schemas import StageVersionInfo, StageVersionsResponse

router = APIRouter()


def _version_size_mb(version_dir: Path) -> float:
    if not version_dir.exists():
        return 0.0
    total = sum(p.stat().st_size for p in version_dir.rglob("*") if p.is_file())
    return round(total / 1e6, 3)


def _current_stage_hash(run_svc: RunService, stage: str) -> str | None:
    """Stage hash for `stage` in the most recently created run, if any."""
    runs = run_svc.list_runs()
    if not runs:
        return None
    for rs in run_svc.get_run_stages(runs[0].run_id):
        if rs.stage_name == stage:
            return rs.stage_hash
    return None


@router.get("/cities/{slug}/stages/{stage}/versions", response_model=StageVersionsResponse)
async def list_stage_versions(slug: str, stage: str, request: Request) -> StageVersionsResponse:
    """List all computed versions for a stage, newest first."""
    project_dir = _project_dir(request, slug)
    stage_svc = StageService(project_dir)
    run_svc = RunService(project_dir)

    current_hash = _current_stage_hash(run_svc, stage)

    versions = [
        StageVersionInfo(
            hash=cs.stage_hash,
            folder=cs.output_directory,
            created_at=cs.computed_at.isoformat(),
            wall_time=cs.execution_time_ms / 1000,
            size_mb=_version_size_mb(project_dir / cs.output_directory),
            is_current=(cs.stage_hash == current_hash),
        )
        for cs in stage_svc.list_versions(stage)
    ]

    return StageVersionsResponse(stage=stage, computed_hash=current_hash, versions=versions)
