"""City endpoints: /api/cities/*, /api/cities/{slug}/dag."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from bikescore_app.bna.services.run_service import RunService
from bikescore_app.bna.services.stage_service import StageNotFoundError, StageService
from bikescore_app.bna.web.dag import read_stage_metrics
from bikescore_app.bna.web.routes._helpers import _project_dir
from bikescore_app.bna.web.schemas import CityCreate, CityInfo, RunInfo, StageStatusInfo

router = APIRouter()


@router.get("/status")
async def get_status(request: Request) -> dict:
    """Return server-side settings readable by the frontend."""
    project_root: Path = request.app.state.project_root
    return {"project_root": str(project_root)}


def _parse_city_toml(project_dir: Path) -> dict:
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]
    toml_path = project_dir / "city.toml"
    if not toml_path.exists():
        return {}
    try:
        with open(toml_path, "rb") as f:
            return tomllib.load(f)
    except Exception:
        return {}


def _city_fields(raw: dict) -> dict:
    city = raw.get("city", raw)
    acquire = raw.get("acquire", {})
    return {
        "name": city.get("name"),
        "country": city.get("country"),
        "region": city.get("region"),
        "fips": city.get("fips") or city.get("fips_code"),
        "tag": city.get("tag"),
        "geofabrik_region": acquire.get("geofabrik_region"),
    }


def _active_dataset_id(project_dir: Path) -> str:
    from bikescore_app.bna.city_config import load_active_dataset_id
    try:
        return load_active_dataset_id(project_dir) or ""
    except Exception:
        return ""


def _active_dataset_label(project_dir: Path, dataset_id: str) -> str:
    if not dataset_id:
        return ""
    try:
        from bikescore_app.bna.services.dataset_service import DatasetService
        ds = DatasetService(project_dir).get_dataset(dataset_id)
        return ds.name or ""
    except Exception:
        return ""


def _cache_size_mb(project_dir: Path) -> float:
    stages_dir = project_dir / "stages"
    if not stages_dir.exists():
        return 0.0
    total = sum(p.stat().st_size for p in stages_dir.rglob("*") if p.is_file())
    return round(total / 1e6, 1)


_MAX_RUNS = 10  # most-recent runs surfaced per city in the project-level CityList


def _run_to_info(run, run_svc: RunService, stage_svc: StageService, project_dir: Path) -> RunInfo:
    """Map a SQLite RunManifest (+ its run_stages) to the RunInfo response shape."""
    stages: dict[str, StageStatusInfo] = {}
    for rs in run_svc.get_run_stages(run.run_id):
        metrics: dict = {}
        try:
            cs = stage_svc.get_stage(rs.stage_hash)
            metrics = read_stage_metrics(project_dir, cs.output_directory)
        except StageNotFoundError:
            pass
        stages[rs.stage_name] = StageStatusInfo(
            name=rs.stage_name,
            status="completed" if rs.computed_here else "cache_hit",
            hash=rs.stage_hash,
            metrics=metrics,
        )
    from bikescore_app.bna.web.stage_meta import STAGE_DESCRIPTIONS
    total = len(STAGE_DESCRIPTIONS)
    started = run.created_at.isoformat() if run.created_at else ""
    updated = (run.completed_at or run.created_at)
    return RunInfo(
        run_id=run.run_id,
        city_slug=run.city_slug,
        run_name=run.name,
        started_at=started,
        updated_at=updated.isoformat() if updated else "",
        status=run.status,
        stages=stages,
        progress=(len(stages) / total) if total else 0.0,
    )


def _city_run_infos(project_dir: Path) -> list[RunInfo]:
    run_svc = RunService(project_dir)
    stage_svc = StageService(project_dir)
    return [
        _run_to_info(r, run_svc, stage_svc, project_dir)
        for r in run_svc.list_runs()[:_MAX_RUNS]
    ]


# ── /api/cities ────────────────────────────────────────────────────────────────

@router.get("/cities", response_model=list[CityInfo])
async def list_cities(request: Request) -> list[CityInfo]:
    """List all cities that have a city.toml under project_root."""
    project_root: Path = request.app.state.project_root

    slugs: set[str] = set()
    if project_root.exists():
        for p in project_root.iterdir():
            if p.is_dir() and (p / "city.toml").exists():
                slugs.add(p.name)

    cities = []
    for slug in sorted(slugs):
        project_dir = project_root / slug
        info = _city_fields(_parse_city_toml(project_dir))
        run_infos = _city_run_infos(project_dir)
        cities.append(
            CityInfo(
                slug=slug,
                name=info.get("name") or slug,
                region=info.get("region"),
                country=info.get("country") or "unknown",
                fips=info.get("fips"),
                tag=info.get("tag"),
                geofabrik_region=info.get("geofabrik_region"),
                project_dir=str(project_dir),
                runs=run_infos,
                cache_size_mb=_cache_size_mb(project_dir),
                active_dataset_id=_active_dataset_id(project_dir),
                active_dataset_label=_active_dataset_label(project_dir, _active_dataset_id(project_dir)),
            )
        )
    return cities


@router.post("/cities", response_model=CityInfo, status_code=201)
async def create_city(body: CityCreate, request: Request) -> CityInfo:
    """Scaffold a new city project directory with city.toml."""
    from bikescore_app.bna.project import (
        AmbiguousPlaceError,
        CityNotFoundError,
        ProjectExistsError,
        create_city_project,
    )

    project_root: Path = request.app.state.project_root

    try:
        result = create_city_project(
            name=body.name,
            country=body.country,
            region=body.region,
            tag=body.tag,
            fips=body.fips,
            template_slug=body.template_slug,
            project_root=project_root,
            skip_geo_validation=body.skip_geo_validation,
        )
    except ProjectExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except AmbiguousPlaceError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "candidates": exc.candidates},
        )
    except CityNotFoundError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return CityInfo(
        slug=result.slug,
        name=result.name,
        country=result.country,
        region=result.region,
        fips=result.fips,
        tag=body.tag,
        geofabrik_region=result.geofabrik_region,
        project_dir=str(result.project_dir),
        runs=[],
        cache_size_mb=0.0,
    )


@router.get("/cities/{slug}", response_model=CityInfo)
async def get_city(slug: str, request: Request) -> CityInfo:
    """Return city info with recent runs and cache size."""
    project_dir = _project_dir(request, slug)
    if not (project_dir / "city.toml").exists():
        raise HTTPException(status_code=404, detail=f"City '{slug}' not found")
    info = _city_fields(_parse_city_toml(project_dir))
    run_infos = _city_run_infos(project_dir)
    return CityInfo(
        slug=slug,
        name=info.get("name") or slug,
        region=info.get("region"),
        country=info.get("country") or "unknown",
        fips=info.get("fips"),
        tag=info.get("tag"),
        geofabrik_region=info.get("geofabrik_region"),
        project_dir=str(project_dir),
        runs=run_infos,
        cache_size_mb=_cache_size_mb(project_dir),
        active_dataset_id=_active_dataset_id(project_dir),
        active_dataset_label=_active_dataset_label(project_dir, _active_dataset_id(project_dir)),
    )


@router.delete("/cities/{slug}", status_code=204)
async def delete_city(slug: str, request: Request):
    """Delete a city project directory and all its data."""
    from fastapi import Response

    from bikescore_app.bna.project import delete_city_project
    project_root: Path = request.app.state.project_root
    try:
        delete_city_project(slug, project_root)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"City '{slug}' not found")
    return Response(status_code=204)


@router.get("/cities/{slug}/dag")
async def get_dag(slug: str, request: Request) -> dict:
    """Return the DAG with live stage status overlaid from the most recent run."""
    from bikescore_app.bna.services.run_service import RunService
    from bikescore_app.bna.services.stage_service import StageService
    from bikescore_app.bna.web.dag import build_dag_status

    project_dir = _project_dir(request, slug)
    nodes, edges = build_dag_status(
        project_dir, StageService(project_dir), RunService(project_dir)
    )
    return {
        "nodes": [n.model_dump() for n in nodes],
        "edges": [e.model_dump() for e in edges],
    }


@router.get("/cities/{slug}/stages/{stage}/summary")
async def stage_summary(slug: str, stage: str, request: Request) -> dict:
    """Return metrics from the most recently computed version of a stage."""
    from bikescore_app.bna.services.stage_service import StageService
    from bikescore_app.bna.web.dag import read_stage_metrics

    project_dir = _project_dir(request, slug)
    versions = StageService(project_dir).list_versions(stage)
    if not versions:
        return {"metrics": {}}

    latest = versions[0]
    return {
        "stage": stage,
        "hash": latest.stage_hash,
        "metrics": read_stage_metrics(project_dir, latest.output_directory),
    }
