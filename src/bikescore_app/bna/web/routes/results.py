"""GET /api/cities/{slug}/results/{filename} — serve export files."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from bikescore_app.bna.web.routes._helpers import _project_dir

router = APIRouter()


def _find_in_exports(project_dir: Path, filename: str, run_id: str | None) -> Path | None:
    """Find filename anywhere under exports/, returning the most recently modified match.

    Uses rglob so it works regardless of directory depth.  If run_id is given we filter
    to directories whose path contains that run_id.
    """
    exports_dir = project_dir / "exports"
    if not exports_dir.exists():
        return None

    candidates = sorted(
        exports_dir.rglob(filename),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if run_id is not None:
        # Strict run-scoping for display/download of a *specific* run: never fall
        # back to the most-recent export across all runs (it could masquerade as
        # this run's data — design-review D6). Display now uses the run-scoped
        # /geojson/{layer} endpoint; this path serves genuine export downloads.
        filtered = [p for p in candidates if run_id in str(p)]
        return filtered[0] if filtered else None

    return candidates[0] if candidates else None


@router.get("/cities/{slug}/results/{filename}")
async def serve_result(
    slug: str,
    filename: str,
    request: Request,
    run_id: str | None = None,
) -> FileResponse:
    """Serve an export file from the exports/ directory."""
    project_dir = _project_dir(request, slug)

    result_path = _find_in_exports(project_dir, filename, run_id)

    if result_path is None:
        raise HTTPException(
            status_code=404,
            detail=f"Result file '{filename}' not found for city '{slug}'",
        )
    return FileResponse(result_path)
