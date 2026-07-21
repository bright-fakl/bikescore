"""Export routes — list/run export targets and bundles via the export registry.

Reuses bikescore_app.bna.export_context (same logic as `cli/export.py`); no business
logic lives here. Exports are written server-side under
``{city_dir}/exports/{timestamp}`` and the written paths (relative to city_dir)
are returned for download via the /export/download endpoint.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from bikescore_app.bna.web.routes._helpers import _city_dir

router = APIRouter()


class ExportTargetInfo(BaseModel):
    target: str
    owner_stage: str
    requires: list[str]
    formats: list[str]
    bundles: list[str]


class ExportBundleInfo(BaseModel):
    name: str
    targets: list[str]
    versioned_dir: bool
    write_readme: bool


class ExportTargetRequest(BaseModel):
    name: str
    format: str
    run_id: str | None = None


class ExportBundleRequest(BaseModel):
    name: str
    run_id: str | None = None
    variant: str | None = None


class ExportResult(BaseModel):
    output_dir: str            # relative to city_dir
    written: list[str]         # relative to city_dir
    skipped: list[str] = []


def _registry():
    import bikescore.stages  # noqa: F401  populate _EXPORT_TARGETS / _EXPORT_BUNDLES

    from bikescore_app.bna.export_context import _EXPORT_BUNDLES, _EXPORT_TARGETS
    return _EXPORT_TARGETS, _EXPORT_BUNDLES


def _resolve_requires(ctx, target) -> None:
    from bikescore_app.bna.export_context import (
        StageOutputNotFoundError,
        resolve_dataset_path,
        resolve_stage_dir,
    )
    for entry in target.requires:
        if entry.startswith("dataset:"):
            name = entry[len("dataset:"):]
            if resolve_dataset_path(ctx.city_dir, ctx.run_id, name) is None:
                raise StageOutputNotFoundError(f"dataset {name!r} not found for run {ctx.run_id!r}")
        else:
            resolve_stage_dir(ctx.city_dir, entry, ctx.run_id)


def _context(city_dir: Path, run_id: str | None):
    from bikescore_app.bna.export_context import NoRunsFoundError, build_export_context
    try:
        return build_export_context(city_dir, run_id)
    except NoRunsFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/cities/{slug}/export/targets", response_model=list[ExportTargetInfo])
async def list_export_targets(slug: str, request: Request) -> list[ExportTargetInfo]:
    _city_dir(request, slug)
    from bikescore_app.bna.export_context import DEFAULT_FORMATS, target_bundles
    targets, _ = _registry()
    return [
        ExportTargetInfo(
            target=name,
            owner_stage=targets[name].owner_stage or "config",
            requires=list(targets[name].requires),
            formats=list(targets[name].formats or DEFAULT_FORMATS[targets[name].kind]),
            bundles=target_bundles(name),
        )
        for name in sorted(targets)
    ]


@router.get("/cities/{slug}/export/bundles", response_model=list[ExportBundleInfo])
async def list_export_bundles(slug: str, request: Request) -> list[ExportBundleInfo]:
    _city_dir(request, slug)
    _, bundles = _registry()
    return [
        ExportBundleInfo(
            name=name,
            targets=sorted(bundles[name].targets),
            versioned_dir=bundles[name].versioned_dir,
            write_readme=bundles[name].write_readme,
        )
        for name in sorted(bundles)
    ]


@router.post("/cities/{slug}/export/target", response_model=ExportResult)
async def export_single_target(slug: str, body: ExportTargetRequest, request: Request) -> ExportResult:
    city_dir = _city_dir(request, slug)
    from bikescore_app.bna.export_context import (
        StageOutputNotFoundError,
        validate_target_formats,
        write_export_target,
    )
    targets, _ = _registry()
    if body.name not in targets:
        raise HTTPException(status_code=404, detail=f"Unknown export target {body.name!r}")
    target = targets[body.name]
    try:
        validate_target_formats(target, [body.format])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    ctx = _context(city_dir, body.run_id)
    try:
        _resolve_requires(ctx, target)
        dest = city_dir / "exports" / datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%S")
        dest.mkdir(parents=True, exist_ok=True)
        written = write_export_target(target, ctx, dest, [body.format], reserved_stems=None)
    except StageOutputNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return ExportResult(
        output_dir=str(dest.relative_to(city_dir)),
        written=[str(Path(p).relative_to(city_dir)) for p in written],
    )


@router.post("/cities/{slug}/export/bundle", response_model=ExportResult)
async def export_bundle(slug: str, body: ExportBundleRequest, request: Request) -> ExportResult:
    import logging
    city_dir = _city_dir(request, slug)
    from bikescore_app.bna.export_context import (
        StageOutputNotFoundError,
        _write_readme,
        create_calver_directory,
        write_export_target,
    )
    _, bundles = _registry()
    targets, _ = _registry()
    if body.name not in bundles:
        raise HTTPException(status_code=404, detail=f"Unknown export bundle {body.name!r}")
    bundle = bundles[body.name]
    ctx = _context(city_dir, body.run_id)

    base = city_dir / "exports"
    base.mkdir(parents=True, exist_ok=True)
    dest = create_calver_directory(ctx.city, base, body.variant) if bundle.versioned_dir else base
    reserved = {bundle.targets[t] for t in bundle.targets if not targets[t].fan_out}

    written: list[str] = []
    skipped: list[str] = []
    logger = logging.getLogger("bikescore")
    for tname, stem in bundle.targets.items():
        target = targets[tname]
        formats = bundle.formats.get(tname, target.formats)
        try:
            _resolve_requires(ctx, target)
            paths = write_export_target(target, ctx, dest, formats, stem, reserved)
            written.extend(str(Path(p).relative_to(city_dir)) for p in paths)
        except StageOutputNotFoundError as exc:
            if tname in bundle.required:
                raise HTTPException(status_code=404, detail=f"required target {tname!r}: {exc}")
            logger.warning("skipping %s: %s", tname, exc)
            skipped.append(f"{tname}: {exc}")

    if bundle.write_readme:
        run_manifest = None
        try:
            from bikescore_app.bna.services.run_service import RunService
            run = RunService(city_dir).get_run(ctx.run_id)
            run_manifest = {"run_name": run.name, "run_id": run.run_id,
                            "started_at": run.created_at, "status": run.status}
        except Exception:
            run_manifest = None
        _write_readme(dest, ctx.city, run_manifest=run_manifest, skipped=skipped or None)

    return ExportResult(
        output_dir=str(dest.relative_to(city_dir)), written=sorted(written), skipped=skipped
    )


@router.get("/cities/{slug}/export/download")
async def download_export(slug: str, path: str, request: Request) -> FileResponse:
    """Serve a file previously written under {city_dir}/exports (path-traversal guarded)."""
    city_dir = _city_dir(request, slug)
    exports_root = (city_dir / "exports").resolve()
    target = (city_dir / path).resolve()
    if exports_root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="export file not found")
    return FileResponse(target, filename=target.name)
