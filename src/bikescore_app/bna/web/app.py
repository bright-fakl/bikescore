"""FastAPI application factory for the bikescore-app web API."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from bikescore_app.bna.web.manager import RunManager
from bikescore_app.bna.web.manager_acquire import AcquireManager
from bikescore_app.bna.web.routes.acquire import router as acquire_router
from bikescore_app.bna.web.routes.attributes import router as attributes_router
from bikescore_app.bna.web.routes.cities import router as cities_router
from bikescore_app.bna.web.routes.config import router as config_router
from bikescore_app.bna.web.routes.datasets_global import router as datasets_global_router
from bikescore_app.bna.web.routes.destinations import router as destinations_router
from bikescore_app.bna.web.routes.editing import router as editing_router
from bikescore_app.bna.web.routes.export import router as export_router
from bikescore_app.bna.web.routes.maintenance import router as maintenance_router
from bikescore_app.bna.web.routes.pbf import router as pbf_router
from bikescore_app.bna.web.routes.results import router as results_router
from bikescore_app.bna.web.routes.runs import router as runs_router
from bikescore_app.bna.web.routes.scenario import router as scenario_router
from bikescore_app.bna.web.routes.stages import router as stages_router
from bikescore_app.bna.web.routes.templates import router as templates_router
from bikescore_app.bna.web.routes.validate import router as validate_router
from bikescore_app.bna.web.routes.versions import router as versions_router
from bikescore_app.bna.web.routes.workspace import router as workspace_router

_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    import logging
    logging.getLogger("bikescore").setLevel(logging.INFO)

    app.state.run_manager = RunManager()

    from bikescore_app.bna.settings import load_settings
    settings = load_settings()
    app.state.acquire_manager = AcquireManager(
        project_root=app.state.project_root,
        pbf_cache_dir=settings.pbf_cache_dir,
    )
    await app.state.acquire_manager.start(asyncio.get_running_loop())

    yield
    app.state.run_manager.shutdown()


def create_app(
    project_root: Path = Path.home() / ".bikescore" / "projects",
    reference_root: Path | None = None,
) -> FastAPI:
    """Create and configure the BNA FastAPI application."""
    app = FastAPI(
        title="bikescore-app API",
        description="bikescore orchestration REST API — multi-city workspace, runs, and web UI.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.project_root = project_root
    app.state.reference_root = reference_root

    from bikescore_app.bna.decision_analysis import AnalysisUnavailable

    @app.exception_handler(AnalysisUnavailable)
    async def _analysis_unavailable_handler(_request, exc: AnalysisUnavailable):
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=503, content={"detail": str(exc)})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(cities_router, prefix="/api")
    app.include_router(runs_router, prefix="/api")
    app.include_router(results_router, prefix="/api")
    app.include_router(stages_router, prefix="/api")
    app.include_router(validate_router, prefix="/api")
    app.include_router(versions_router, prefix="/api")
    app.include_router(config_router, prefix="/api")
    app.include_router(workspace_router, prefix="/api")
    app.include_router(templates_router, prefix="/api")
    app.include_router(maintenance_router, prefix="/api")
    app.include_router(datasets_global_router, prefix="/api")
    app.include_router(acquire_router, prefix="/api/cities/{slug}")
    app.include_router(export_router, prefix="/api")
    app.include_router(pbf_router, prefix="/api")
    app.include_router(scenario_router, prefix="/api")
    app.include_router(editing_router, prefix="/api")
    app.include_router(destinations_router, prefix="/api")
    app.include_router(attributes_router, prefix="/api")

    static_dir = Path(__file__).parent / "static"
    if static_dir.exists() and any(static_dir.iterdir()):
        assets_dir = static_dir / "assets"
        index_path = static_dir / "index.html"

        @app.get("/assets/{filename:path}", include_in_schema=False)
        async def serve_asset(filename: str) -> FileResponse:
            asset_path = assets_dir / filename
            if not asset_path.is_file():
                raise HTTPException(status_code=404)
            return FileResponse(asset_path, headers=_NO_CACHE)

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            return FileResponse(index_path, headers=_NO_CACHE)

    return app
