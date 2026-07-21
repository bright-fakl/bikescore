"""Stage endpoints: static metadata, city stage list, hash-based queries."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from bikescore_app.bna.services.stage_service import StageNotFoundError
from bikescore_app.bna.web.routes._helpers import _stage_service
from bikescore_app.bna.web.schemas import ComputedStageResponse
from bikescore_app.bna.web.stage_meta import STAGE_DESCRIPTIONS

router = APIRouter()


def _stage_to_response(s) -> ComputedStageResponse:
    return ComputedStageResponse(
        hash=s.stage_hash,
        stage_name=s.stage_name,
        stage_version=s.stage_version,
        pipeline_version="",
        input_hashes=s.input_hashes,
        dataset_id="",
        param_snapshot=s.param_snapshot,
        output_summary=s.output_summary,
        created_at=s.computed_at.isoformat(),
        status="completed",
    )


# ── Static pipeline stage metadata ────────────────────────────────────────────

@router.get("/stages")
async def list_stages() -> list[dict]:
    """Return static metadata for all pipeline stages."""
    return [{"id": stage_id, **meta} for stage_id, meta in STAGE_DESCRIPTIONS.items()]


# ── City-scoped dynamic stage list ────────────────────────────────────────────

@router.get("/cities/{slug}/stages", response_model=list[ComputedStageResponse])
async def list_city_stages(slug: str, request: Request) -> list[ComputedStageResponse]:
    """Return all computed stage metadata records for a city."""
    svc = _stage_service(request, slug)
    try:
        stages = svc.list_stages()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return [_stage_to_response(s) for s in stages]


# ── Hash-based stage queries ──────────────────────────────────────────────────

@router.get("/stages/{hash}", response_model=ComputedStageResponse)
async def get_stage(hash: str, city_slug: str, request: Request) -> ComputedStageResponse:
    """Get a ComputedStage record by hash."""
    svc = _stage_service(request, city_slug)
    try:
        stage = svc.get_stage(hash)
    except StageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Stage hash '{hash}' not found")
    return _stage_to_response(stage)


@router.get("/stages/{hash}/upstream", response_model=list[ComputedStageResponse])
async def get_stage_upstream(hash: str, city_slug: str, request: Request) -> list[ComputedStageResponse]:
    """Return the stages whose hashes are in this stage's input_hashes."""
    svc = _stage_service(request, city_slug)
    try:
        stages = svc.get_upstream(hash)
    except StageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Stage hash '{hash}' not found")
    return [_stage_to_response(s) for s in stages]


@router.get("/stages/{hash}/downstream", response_model=list[ComputedStageResponse])
async def get_stage_downstream(hash: str, city_slug: str, request: Request) -> list[ComputedStageResponse]:
    """Return all stages that take this stage as input."""
    svc = _stage_service(request, city_slug)
    try:
        stages = svc.get_downstream(hash)
    except StageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Stage hash '{hash}' not found")
    return [_stage_to_response(s) for s in stages]


@router.get("/stages/{hash}/runs")
async def get_stage_runs(hash: str, city_slug: str, request: Request) -> list[dict]:
    """Return run manifests that reference this stage hash."""
    svc = _stage_service(request, city_slug)
    try:
        manifests = svc.get_stage_runs(hash)
    except StageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Stage hash '{hash}' not found")
    return [
        {
            "run_id": m.run_id,
            "name": m.name,
            "city_slug": m.city_slug,
            "status": m.status,
            "created_at": m.created_at.isoformat(),
        }
        for m in manifests
    ]
