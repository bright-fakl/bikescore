"""Acquire endpoints: POST /api/cities/{slug}/acquire + SSE stream."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from bikescore_app.bna.web.routes._helpers import _project_dir
from bikescore_app.bna.web.schemas import AcquireJobResponse, AcquireRequest, ManualAcquireRequest

router = APIRouter()


@router.post("/acquire", response_model=AcquireJobResponse)
async def start_acquire(
    slug: str,
    body: AcquireRequest,
    request: Request,
) -> AcquireJobResponse:
    """Start an acquire job. Returns job_id for SSE streaming."""
    project_dir = _project_dir(request, slug)
    acquire_manager = request.app.state.acquire_manager

    toml_path = project_dir / "city.toml"
    if not toml_path.exists():
        raise HTTPException(
            status_code=422,
            detail=f"City '{slug}' not configured. Add a city.toml first.",
        )

    if body.type != "all":
        from bikescore_app.bna.city_config import load_active_dataset_id
        active_set = load_active_dataset_id(project_dir)
        if not active_set:
            raise HTTPException(
                status_code=422,
                detail="No active data set — run a full acquire first.",
            )

    if acquire_manager.is_running(slug):
        raise HTTPException(
            status_code=409,
            detail=f"Acquire job already running for '{slug}'.",
        )

    job_id = str(uuid.uuid4())
    acquire_manager.create_job(slug, job_id)

    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, acquire_manager.run_acquire, slug, body, job_id)

    return AcquireJobResponse(job_id=job_id)


@router.get("/acquire/stream")
async def acquire_stream(
    slug: str,
    job_id: str,
    request: Request,
) -> StreamingResponse:
    """SSE stream of acquire progress events."""
    acquire_manager = request.app.state.acquire_manager
    queue = acquire_manager.get_queue(job_id)
    if queue is None:
        raise HTTPException(status_code=404, detail=f"Acquire job '{job_id}' not found.")

    async def event_generator():
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") in ("acquire_complete", "acquire_error"):
                    break
            except TimeoutError:
                yield ": keep-alive\n\n"
            except asyncio.CancelledError:
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/acquire/manual", response_model=AcquireJobResponse)
async def start_manual_acquire(
    slug: str,
    body: ManualAcquireRequest,
    request: Request,
) -> AcquireJobResponse:
    """Register manually supplied server-side files as an immutable dataset."""
    project_dir = _project_dir(request, slug)
    acquire_manager = request.app.state.acquire_manager

    toml_path = project_dir / "city.toml"
    if not toml_path.exists():
        raise HTTPException(
            status_code=422,
            detail=f"City '{slug}' not configured. Add a city.toml first.",
        )

    if body.pbf is None and body.boundary is None and body.census is None             and body.lodes_main is None and body.lodes_aux is None:
        raise HTTPException(status_code=422, detail="No files specified.")

    if acquire_manager.is_running(slug):
        raise HTTPException(
            status_code=409,
            detail=f"Acquire job already running for '{slug}'.",
        )

    job_id = str(uuid.uuid4())
    acquire_manager.create_job(slug, job_id)

    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, acquire_manager.run_manual_acquire, slug, body, job_id)

    return AcquireJobResponse(job_id=job_id)


@router.post("/acquire/upload-temp")
async def upload_temp_file(
    slug: str,
    request: Request,
) -> dict:
    """Upload a file to a temporary server location and return its path.

    Used by the manual-acquire UI so users can pick local files via a
    browser file dialog rather than typing server paths by hand.
    """
    import shutil

    from fastapi import UploadFile

    form = await request.form()
    file: UploadFile = form["file"]  # type: ignore[assignment]

    project_dir = _project_dir(request, slug)
    uploads_dir = project_dir / "data" / "_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    # Use the original filename; overwrite if it already exists
    dest = uploads_dir / (file.filename or "upload")
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    return {"path": str(dest)}


@router.get("/acquire/status")
async def acquire_status(slug: str, request: Request) -> dict:
    """Return whether an acquire job is currently running for this city."""
    acquire_manager = request.app.state.acquire_manager
    running = acquire_manager.is_running(slug)
    job_id = None
    if running:
        with acquire_manager._lock:
            job_id = acquire_manager._active.get(slug)
    return {"running": running, "job_id": job_id}
