"""Maintenance endpoints: POST /api/cities/{slug}/gc, GET /api/cities/{slug}/integrity."""

from __future__ import annotations

from fastapi import APIRouter, Request

from bikescore_app.bna.web.routes._helpers import _maintenance_service
from bikescore_app.bna.web.schemas import GCRunRequest, IntegrityReportResponse

router = APIRouter()


@router.post("/cities/{slug}/gc")
async def run_gc(slug: str, request: Request, body: GCRunRequest = GCRunRequest()) -> dict:
    """Remove orphaned stage directories not referenced by any run manifest."""
    svc = _maintenance_service(request, slug)
    summary = svc.gc(dry_run=body.dry_run)
    return {
        "stages_removed": summary.stages_removed,
        "bytes_reclaimed": summary.bytes_reclaimed,
        "dry_run": body.dry_run,
    }


@router.get("/cities/{slug}/integrity", response_model=IntegrityReportResponse)
async def integrity_check(slug: str, request: Request) -> IntegrityReportResponse:
    """Check consistency of manifests, stage dirs, and datasets."""
    svc = _maintenance_service(request, slug)
    report = svc.integrity_check()
    return IntegrityReportResponse(
        broken_runs=report.broken_runs,
        corrupt_output_dirs=report.corrupt_output_dirs,
        orphaned_stages=report.orphaned_stages,
        unavailable_datasets=report.unavailable_datasets,
        ok=not (report.broken_runs or report.orphaned_stages or report.unavailable_datasets or report.corrupt_output_dirs),
    )
