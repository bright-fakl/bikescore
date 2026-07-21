"""AcquireManager — threaded acquire jobs with SSE event bridge."""

from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bikescore_app.bna.web.schemas import AcquireRequest, ManualAcquireRequest

_logger = logging.getLogger("bikescore")


def _default_pbf_cache_dir() -> Path:
    from bikescore_app.bna.settings import default_pbf_cache_dir
    return default_pbf_cache_dir()


class AcquireManager:
    """Server-level singleton that manages active acquire jobs."""

    def __init__(self, project_root: Path, pbf_cache_dir: Path | None = None) -> None:
        self._project_root = project_root
        self._pbf_cache_dir = pbf_cache_dir or _default_pbf_cache_dir()
        self._jobs: dict[str, asyncio.Queue] = {}   # job_id → event queue
        self._active: dict[str, str] = {}            # slug → job_id
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    async def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def is_running(self, slug: str) -> bool:
        with self._lock:
            return slug in self._active

    def get_queue(self, job_id: str) -> asyncio.Queue | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _post(self, job_id: str, event: dict) -> None:
        if self._loop is None:
            return
        with self._lock:
            q = self._jobs.get(job_id)
        if q is not None:
            self._loop.call_soon_threadsafe(q.put_nowait, event)

    def create_job(self, slug: str, job_id: str) -> None:
        with self._lock:
            self._jobs[job_id] = asyncio.Queue()
            self._active[slug] = job_id

    def run_acquire(self, slug: str, body: AcquireRequest, job_id: str) -> None:
        """Blocking — run in thread pool executor. Posts events via call_soon_threadsafe."""
        from bikescore_app.bna.web.manager import _SSELogHandler

        project_dir = self._project_root / slug
        logs_dir = project_dir / "data" / "logs"
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            logs_dir = None

        log_file: Path | None = (logs_dir / f"{job_id}.log") if logs_dir is not None else None
        handler: _SSELogHandler | None = None
        if self._loop is not None:
            with self._lock:
                q = self._jobs.get(job_id)
            if q is not None:
                handler = _SSELogHandler(self._loop, q, log_file=log_file)
                handler.setLevel(logging.INFO)
                _logger.addHandler(handler)

        dataset_id: str | None = None
        failed = False
        try:
            _logger.info("acquire_start  slug=%s  type=%s  job_id=%s", slug, body.type, job_id)
            self._post(job_id, {
                "type": "acquire_start",
                "job_id": job_id,
                "acquire_type": body.type,
            })
            dataset_id = self._do_acquire(slug, body, job_id)
        except Exception as exc:
            failed = True
            _logger.error("acquire_error  slug=%s  error=%s", slug, exc)
            self._post(job_id, {
                "type": "acquire_error",
                "job_id": job_id,
                "error": str(exc),
            })
        finally:
            with self._lock:
                self._active.pop(slug, None)
            if handler is not None:
                _logger.removeHandler(handler)
                handler.close()
            # Rename log to tie it to its dataset (or mark as failed).
            if log_file is not None and log_file.exists():
                if failed:
                    log_file.rename(logs_dir / f"{job_id}-failed.log")
                elif dataset_id:
                    log_file.rename(logs_dir / f"ds-{dataset_id}.log")

    def _do_acquire(self, slug: str, body: AcquireRequest, job_id: str) -> str | None:
        from bikescore_app.bna.city_config import set_active_dataset
        from bikescore_app.bna.services.acquire_service import AcquireService
        from bikescore_app.bna.services.dataset_service import DatasetService

        project_dir = self._project_root / slug
        svc = AcquireService(project_dir, pbf_cache_dir=self._pbf_cache_dir)

        self._post(job_id, {
            "type": "acquire_step", "job_id": job_id,
            "step": "acquire", "status": "started",
            "message": "Starting acquire (boundary, OSM, census, LODES)…",
        })
        ds = svc.acquire(
            name=body.name or None,
            force=body.fresh_osm,
        )
        if body.tags:
            DatasetService(project_dir).tag(ds.dataset_id, body.tags)
        self._post(job_id, {
            "type": "acquire_step", "job_id": job_id,
            "step": "acquire", "status": "done",
            "message": f"Dataset created: {ds.dataset_id}",
        })
        set_active_dataset(project_dir, ds.dataset_id)
        self._post(job_id, {
            "type": "acquire_complete", "job_id": job_id,
            "dataset_id": ds.dataset_id,
            "created_at": ds.created_at.isoformat(),
        })
        return ds.dataset_id

    def run_manual_acquire(self, slug: str, body: ManualAcquireRequest, job_id: str) -> None:
        """Blocking — run in thread pool executor. Posts events via call_soon_threadsafe."""
        from bikescore_app.bna.web.manager import _SSELogHandler

        project_dir = self._project_root / slug
        logs_dir = project_dir / "data" / "logs"
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            logs_dir = None

        log_file = (logs_dir / f"{job_id}.log") if logs_dir is not None else None
        handler = None
        if self._loop is not None:
            with self._lock:
                q = self._jobs.get(job_id)
            if q is not None:
                handler = _SSELogHandler(self._loop, q, log_file=log_file)
                handler.setLevel(logging.INFO)
                _logger.addHandler(handler)

        dataset_id: str | None = None
        failed = False
        try:
            _logger.info("manual_acquire_start  slug=%s  job_id=%s", slug, job_id)
            self._post(job_id, {"type": "acquire_start", "job_id": job_id, "acquire_type": "manual"})
            dataset_id = self._do_manual_acquire(slug, body, job_id)
        except Exception as exc:
            failed = True
            _logger.error("manual_acquire_error  slug=%s  error=%s", slug, exc)
            self._post(job_id, {"type": "acquire_error", "job_id": job_id, "error": str(exc)})
        finally:
            with self._lock:
                self._active.pop(slug, None)
            if handler is not None:
                _logger.removeHandler(handler)
                handler.close()
            if log_file is not None and log_file.exists():
                if failed:
                    log_file.rename(logs_dir / f"{job_id}-failed.log")
                elif dataset_id:
                    log_file.rename(logs_dir / f"ds-{dataset_id}.log")

    def _register_manual_file(self, svc, city_dir: Path, datasets_dir: Path,
                               role: str, src_path: Path, vintage_tag: str):
        """Dedup *src_path* against existing data_files; if new, copy it into
        ``datasets_dir`` and register it (mirrors cli/dataset.py's manual
        registration convention)."""
        from bikescore.acquire import _sha256_file

        content_hash = _sha256_file(src_path)
        existing = svc.find_data_file(role, content_hash)
        if existing is not None:
            return existing

        dest = datasets_dir / f"manual-{role}-{vintage_tag}-{src_path.name}"
        if dest.exists():
            dest = datasets_dir / f"manual-{role}-{vintage_tag}-{content_hash[:8]}-{src_path.name}"
        shutil.copy2(src_path, dest)
        return svc.register_file(
            role=role,
            origin="manual",
            vintage_tag=vintage_tag,
            local_file_path=str(dest.relative_to(city_dir)),
            content_hash=content_hash,
            size_mb=round(dest.stat().st_size / 1e6, 3),
        )

    def _do_manual_acquire(self, slug: str, body: ManualAcquireRequest, job_id: str) -> str | None:
        from bikescore.stages.parse import pre_clip_pbf

        from bikescore_app.bna.city_config import set_active_dataset
        from bikescore_app.bna.services.dataset_service import DatasetNotFoundError, DatasetService

        project_dir = self._project_root / slug
        svc = DatasetService(project_dir)
        datasets_dir = project_dir / "datasets"
        datasets_dir.mkdir(parents=True, exist_ok=True)

        try:
            base_files = svc.resolve_dataset_ref("last").files
        except DatasetNotFoundError:
            base_files = {}

        vintage_tag = datetime.now(UTC).strftime("%Y-%m-%d")
        new_files: dict[str, str] = {}

        # ── Boundary ──────────────────────────────────────────────────────────
        if body.boundary is not None:
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "boundary", "status": "started",
                                "message": "Storing boundary…"})
            boundary_file = self._register_manual_file(
                svc, project_dir, datasets_dir, "boundary", Path(body.boundary), vintage_tag,
            )
            new_files["boundary"] = boundary_file.file_id
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "boundary", "status": "done",
                                "message": "Boundary stored."})

        # ── OSM PBF ───────────────────────────────────────────────────────────
        if body.pbf is not None:
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "osm", "status": "started",
                                "message": "Processing OSM data…"})
            pbf_path = Path(body.pbf)
            if not body.pbf_is_clipped:
                boundary_file_id = new_files.get("boundary") or base_files.get("boundary")
                if boundary_file_id is None:
                    raise ValueError("A boundary is required to clip an unclipped PBF.")
                boundary_path = project_dir / svc.get_data_file(boundary_file_id).local_file_path
                import geopandas as gpd
                boundary_gdf = gpd.read_file(boundary_path)
                if boundary_gdf.crs is None or boundary_gdf.crs.to_epsg() != 4326:
                    boundary_gdf = boundary_gdf.to_crs(epsg=4326)
                with tempfile.TemporaryDirectory() as _tmp:
                    tmp_dir = Path(_tmp)
                    clipped_tmp = pre_clip_pbf(pbf_path, boundary_gdf, 0.0, tmp_dir)
                    osm_file = self._register_manual_file(
                        svc, project_dir, datasets_dir, "osm", clipped_tmp, vintage_tag,
                    )
            else:
                osm_file = self._register_manual_file(
                    svc, project_dir, datasets_dir, "osm", pbf_path, vintage_tag,
                )
            new_files["osm"] = osm_file.file_id
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "osm", "status": "done",
                                "message": "OSM data processed."})

        # ── Census ────────────────────────────────────────────────────────────
        if body.census is not None:
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "census", "status": "started", "message": "Storing census data…"})
            census_file = self._register_manual_file(
                svc, project_dir, datasets_dir, "census", Path(body.census), vintage_tag,
            )
            new_files["census"] = census_file.file_id
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "census", "status": "done", "message": "Census data stored."})

        # ── LODES ─────────────────────────────────────────────────────────────
        if body.lodes_main is not None:
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "lodes", "status": "started", "message": "Storing LODES data…"})
            lodes_main_file = self._register_manual_file(
                svc, project_dir, datasets_dir, "lodes_main", Path(body.lodes_main), vintage_tag,
            )
            new_files["lodes_main"] = lodes_main_file.file_id
            if body.lodes_aux is not None:
                lodes_aux_file = self._register_manual_file(
                    svc, project_dir, datasets_dir, "lodes_aux", Path(body.lodes_aux), vintage_tag,
                )
                new_files["lodes_aux"] = lodes_aux_file.file_id
            self._post(job_id, {"type": "acquire_step", "job_id": job_id,
                                "step": "lodes", "status": "done", "message": "LODES data stored."})
        elif body.lodes_aux is not None:
            lodes_aux_file = self._register_manual_file(
                svc, project_dir, datasets_dir, "lodes_aux", Path(body.lodes_aux), vintage_tag,
            )
            new_files["lodes_aux"] = lodes_aux_file.file_id

        if not new_files:
            raise ValueError("No files supplied for manual acquire.")

        files = {**base_files, **new_files}
        ds = svc.find_or_create_dataset(files, name=body.name or None)
        if body.tags:
            svc.tag(ds.dataset_id, body.tags)
        set_active_dataset(project_dir, ds.dataset_id)

        self._post(job_id, {
            "type": "acquire_complete", "job_id": job_id,
            "dataset_id": ds.dataset_id,
            "created_at": ds.created_at.isoformat(),
            "changed": True,
        })
        return ds.dataset_id
