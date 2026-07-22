"""PBF cache routes (project-global) — list, gc, download.

Reuses bikescore_bna.acquire helpers and DatasetService.referenced_pbf_sha256s (same
logic as `cli/pbf.py`). The PBF cache is shared across all cities, so these
routes are not city-scoped.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class PbfEntry(BaseModel):
    path: str
    name: str
    url: str | None = None
    downloaded_at: str | None = None
    size_mb: float
    sha256: str


class PbfGcRequest(BaseModel):
    dry_run: bool = True
    region: str | None = None
    country: str | None = None


class PbfGcResult(BaseModel):
    removed: list[str]
    reclaimed_mb: float
    dry_run: bool


class PbfDownloadRequest(BaseModel):
    region: str
    country: str
    force: bool = False


def _pbf_cache_dir(request: Request) -> Path:
    cache = getattr(request.app.state, "pbf_cache_dir", None)
    if cache is not None:
        return Path(cache)
    from bikescore.bna.settings import load_settings
    return load_settings().pbf_cache_dir


def _project_root(request: Request) -> Path:
    return request.app.state.project_root


@router.get("/pbf", response_model=list[PbfEntry])
async def list_pbf(request: Request) -> list[PbfEntry]:
    from bikescore_bna.acquire import list_cached_pbfs
    cache_dir = _pbf_cache_dir(request)
    if not cache_dir.exists():
        return []
    return [
        PbfEntry(
            path=str(e.path), name=e.path.name, url=e.url,
            downloaded_at=e.downloaded_at,
            size_mb=round(e.size_bytes / 1024 / 1024, 1), sha256=e.sha256,
        )
        for e in list_cached_pbfs(cache_dir)
    ]


@router.post("/pbf/gc", response_model=PbfGcResult)
async def gc_pbf(body: PbfGcRequest, request: Request) -> PbfGcResult:
    from bikescore_bna.acquire import list_cached_pbfs

    from bikescore.bna.services.dataset_service import referenced_pbf_sha256s

    cache_dir = _pbf_cache_dir(request)
    if not cache_dir.exists():
        return PbfGcResult(removed=[], reclaimed_mb=0.0, dry_run=body.dry_run)

    referenced = referenced_pbf_sha256s(_project_root(request))
    entries = list_cached_pbfs(cache_dir)
    if body.country:
        needle = f"/{body.country.lower()}/"
        entries = [e for e in entries if needle in (e.url or "").lower()]
    if body.region:
        entries = [e for e in entries if body.region.lower() in (e.url or "").lower()]

    orphans = [e for e in entries if e.sha256 not in referenced]
    reclaimed = sum(e.size_bytes for e in orphans) / 1024 / 1024
    removed = [e.path.name for e in orphans]
    if not body.dry_run:
        for e in orphans:
            e.path.unlink(missing_ok=True)
            Path(str(e.path) + ".meta.json").unlink(missing_ok=True)
    return PbfGcResult(removed=removed, reclaimed_mb=round(reclaimed, 1), dry_run=body.dry_run)


@router.post("/pbf/download", response_model=PbfEntry)
async def download_pbf(body: PbfDownloadRequest, request: Request) -> PbfEntry:
    from bikescore_bna.acquire import (
        _GEOFABRIK_BASE,
        AcquireConfig,
        _download_pbf_by_url,
        _geofabrik_url_for,
    )
    config = AcquireConfig(pbf_cache_dir=_pbf_cache_dir(request), force_download=body.force)
    url = _geofabrik_url_for(body.country, body.region, _GEOFABRIK_BASE)
    cache_path, meta = _download_pbf_by_url(url, config)
    return PbfEntry(
        path=str(cache_path), name=Path(cache_path).name, url=url,
        downloaded_at=getattr(meta, "downloaded_at", None),
        size_mb=round(meta.size_bytes / 1024 / 1024, 1), sha256=meta.sha256,
    )
