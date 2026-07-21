"""Global dataset endpoints: /api/datasets/... (city-scoped via city_slug)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel

from bikescore_app.bna.services.dataset_service import (
    DatasetInUseError,
    DatasetNotFoundError,
    DatasetProtectedError,
)
from bikescore_app.bna.web.routes._helpers import _dataset_service, _run_service
from bikescore_app.bna.web.schemas import DatasetResponse, DeletionSummaryResponse, TagsRequest


class DatasetRenameRequest(BaseModel):
    name: str


router = APIRouter()


def _dataset_to_response(ds, run_count: int = 0) -> DatasetResponse:
    return DatasetResponse(
        dataset_id=ds.dataset_id,
        name=ds.name or "",
        description=ds.description or "",
        source_url=None,
        acquired_at=ds.created_at.isoformat(),
        size_mb=0.0,
        file_refs=list(ds.files.values()),
        source_available=True,
        protected=ds.protected,
        tags=ds.tags,
        run_count=run_count,
    )


def _run_count(request: Request, slug: str, dataset_id: str) -> int:
    try:
        return len(_run_service(request, slug).list_runs(dataset_id=dataset_id))
    except Exception:
        return 0


@router.get("/cities/{slug}/datasets", response_model=list[DatasetResponse])
async def list_city_datasets(slug: str, request: Request) -> list[DatasetResponse]:
    """List datasets for a specific city."""
    svc = _dataset_service(request, slug)
    try:
        datasets = svc.list_datasets()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return [
        _dataset_to_response(ds, run_count=_run_count(request, slug, ds.dataset_id))
        for ds in datasets
    ]


@router.get("/datasets/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(dataset_id: str, city_slug: str, request: Request) -> DatasetResponse:
    """Get a single dataset by ID for a city."""
    svc = _dataset_service(request, city_slug)
    try:
        ds = svc.get_dataset(dataset_id)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return _dataset_to_response(ds, run_count=_run_count(request, city_slug, ds.dataset_id))


@router.post("/datasets/{dataset_id}/protect", status_code=204)
async def protect_dataset(dataset_id: str, city_slug: str, request: Request) -> Response:
    """Mark a dataset as protected (cannot be deleted)."""
    svc = _dataset_service(request, city_slug)
    try:
        svc.protect(dataset_id)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return Response(status_code=204)


@router.delete("/datasets/{dataset_id}/protect", status_code=204)
async def unprotect_dataset(dataset_id: str, city_slug: str, request: Request) -> Response:
    """Remove protection from a dataset."""
    svc = _dataset_service(request, city_slug)
    try:
        svc.unprotect(dataset_id)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return Response(status_code=204)


@router.patch("/datasets/{dataset_id}/name", status_code=204)
async def rename_dataset(
    dataset_id: str, city_slug: str, body: DatasetRenameRequest, request: Request
) -> Response:
    """Update the display name of a dataset."""
    svc = _dataset_service(request, city_slug)
    try:
        svc.update_meta(dataset_id, name=body.name)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return Response(status_code=204)


@router.post("/datasets/{dataset_id}/tags", status_code=204)
async def tag_dataset(dataset_id: str, city_slug: str, body: TagsRequest, request: Request) -> Response:
    """Replace the tag list on a dataset."""
    svc = _dataset_service(request, city_slug)
    try:
        svc.tag(dataset_id, body.tags)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return Response(status_code=204)


@router.delete("/datasets/{dataset_id}", response_model=DeletionSummaryResponse)
async def delete_dataset(
    dataset_id: str,
    city_slug: str,
    request: Request,
    cascade: bool = Query(default=False),
) -> DeletionSummaryResponse:
    """Delete a dataset. cascade=true also marks dependent runs as failed."""
    svc = _dataset_service(request, city_slug)
    try:
        svc.delete(dataset_id, cascade=cascade)
    except DatasetNotFoundError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    except (DatasetInUseError, DatasetProtectedError) as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return DeletionSummaryResponse(runs_deleted=0, stages_deleted=0, bytes_reclaimed=0)


@router.get("/datasets/{dataset_id}/runs")
async def get_dataset_runs(
    dataset_id: str, city_slug: str, request: Request
) -> list[dict]:
    """Return runs for a city that reference this dataset."""
    run_svc = _run_service(request, city_slug)
    try:
        manifests = run_svc.list_runs(dataset_id=dataset_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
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
