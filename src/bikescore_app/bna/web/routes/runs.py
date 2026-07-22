"""Run endpoints: /api/cities/{slug}/run*, /api/cities/{slug}/runs/{id}*, stop."""

from __future__ import annotations

import json
from pathlib import Path

from bikescore.config import ConfigValidationError
from fastapi import APIRouter, HTTPException, Request

from bikescore_app.bna.services.run_service import (
    RunNotActiveError,
    RunNotFoundError,
    RunProtectedError,
)
from bikescore_app.bna.services.stage_service import StageNotFoundError
from bikescore_app.bna.web.routes._helpers import _city_dir, _run_service, _stage_service
from bikescore_app.bna.web.schemas import (
    ComputedStageResponse,
    DeletionSummaryResponse,
    DiffEntryResponse,
    RunComparisonResponse,
    RunManifestResponse,
    RunNameRequest,
    RunPlanResponse,
    RunRequest,
    RunStartResponse,
    StagePlanResponse,
    TagsRequest,
)
from bikescore_app.engine.engine import DuplicateRunNameError, NoStagesComputeError

router = APIRouter()


def _bikescore_version() -> str:
    import bikescore
    return bikescore.__version__


def _run_dataset_id(svc, run_id: str) -> str:
    datasets = svc.get_run_datasets(run_id)
    return datasets[0].dataset_id if datasets else ""


def _manifest_to_response(m, stages: list | None = None, datasets: list | None = None) -> RunManifestResponse:
    stages = stages or []
    datasets = datasets or []
    return RunManifestResponse(
        run_id=m.run_id,
        name=m.name or "",
        city_slug=m.city_slug,
        pipeline_version=_bikescore_version(),
        dataset_id=datasets[0].dataset_id if datasets else "",
        config_params=m.config_snapshot.get("params", {}),
        stage_hashes={s.stage_name: s.stage_hash for s in stages},
        computed_in_this_run=sorted(s.stage_name for s in stages if s.computed_here),
        status=m.status,
        protected=m.protected,
        tags=m.tags,
        created_at=m.created_at.isoformat(),
        completed_at=m.completed_at.isoformat() if m.completed_at else None,
        error_message=getattr(m, "error_message", None),
    )


def _stage_to_response(s) -> ComputedStageResponse:
    return ComputedStageResponse(
        hash=s.stage_hash,
        stage_name=s.stage_name,
        stage_version=s.stage_version,
        pipeline_version=_bikescore_version(),
        input_hashes=s.input_hashes,
        dataset_id="",
        param_snapshot=s.param_snapshot or {},
        output_summary=s.output_summary or {},
        created_at=s.computed_at.isoformat(),
        status="completed",
    )


async def start_run_handler(
    slug: str,
    body: RunRequest,
    request: Request,
) -> RunStartResponse:
    """Plan a run synchronously, then execute its compute stages in the background.

    Returns the run_id immediately; the frontend polls
    GET /api/cities/{slug}/runs/{run_id} for progress.
    """
    city_dir = _city_dir(request, slug)
    run_manager = request.app.state.run_manager
    svc = _run_service(request, slug)

    toml_path = city_dir / "city.toml"
    if not toml_path.exists():
        raise HTTPException(
            status_code=422,
            detail=f"City '{slug}' not configured. Add a city.toml first.",
        )

    # --like: launch-time copy of a prior run's scenario/--set/dataset selection
    # (design-review D3/§3.3; mirrors `bikescore run new --like`). No stored edge.
    # The run launcher (Phase 30g) layers its own scenarios/--set/dataset on top:
    # like-seed first, then the explicit request (append scenarios, override --set,
    # override dataset).
    seed_scenarios: list[str] = []
    seed_set: dict[str, str] = {}
    seed_dataset: str | None = None
    if body.like_run_id:
        try:
            seed = svc.get_run(body.like_run_id)
        except RunNotFoundError:
            raise HTTPException(
                status_code=404, detail=f"Run '{body.like_run_id}' not found"
            )
        snap = seed.config_snapshot or {}
        seed_scenarios = list(snap.get("scenarios", []) or [])
        seed_set = {str(k): str(v) for k, v in (snap.get("set", {}) or {}).items()}
        seed_dataset = snap.get("dataset")

    scenarios = list(seed_scenarios)
    for name in body.scenarios or []:
        if name not in scenarios:
            scenarios.append(name)
    set_overrides = {**seed_set, **{str(k): str(v) for k, v in (body.set_overrides or {}).items()}}
    dataset = body.dataset or seed_dataset

    try:
        run_id, state = svc.prepare_run(
            slug,
            run_name=body.run_name,
            from_stage=body.from_stage,
            to_stage=body.until_stage,
            scenarios=scenarios or None,
            set_overrides=set_overrides or None,
            dataset=dataset,
        )
    except NoStagesComputeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except DuplicateRunNameError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ConfigValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    import logging as _logging
    _bg_logger = _logging.getLogger("bikescore.run")

    def _execute_in_background() -> None:
        try:
            svc.execute_run(run_id, state)
        except Exception as exc:
            # Engine already wrote status='failed'+error_message+full traceback to the
            # run log. Emit one concise line to the terminal so operators know a run
            # failed without seeing a raw traceback.
            log_path = request.app.state.project_root / slug / "runs" / f"{run_id}.log"
            _bg_logger.error("Run %s failed: %s  (see %s)", run_id, exc, log_path)

    run_manager.submit(_execute_in_background)
    return RunStartResponse(run_id=run_id)


# ── POST /api/cities/{slug}/run/plan ─────────────────────────────────────────

@router.post("/cities/{slug}/run/plan", response_model=RunPlanResponse)
async def plan_run(slug: str, body: RunRequest, request: Request) -> RunPlanResponse:
    """Dry-run: show which stages would compute vs reuse."""
    city_dir = _city_dir(request, slug)
    svc = _run_service(request, slug)

    toml_path = city_dir / "city.toml"
    if not toml_path.exists():
        raise HTTPException(status_code=422, detail=f"City '{slug}' not configured")

    try:
        plans = svc.plan_run(
            from_stage=body.from_stage,
            until_stage=body.until_stage,
            scenarios=body.scenarios or None,
            set_overrides=body.set_overrides or None,
            dataset=body.dataset,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return RunPlanResponse(
        stages=[
            StagePlanResponse(
                stage_name=p.stage_name,
                action=p.action,
                reason=p.reason,
                reuse_hash=p.existing_hash,
            )
            for p in plans
        ]
    )


# ── GET /api/cities/{slug}/run/suggest-name ─────────────────────────────────

@router.get("/cities/{slug}/run/suggest-name")
async def suggest_run_name(slug: str, request: Request) -> dict:
    """Return a unique auto-generated name for a new run in the city."""
    from bikescore_app.bna.run_names import generate_run_name
    from bikescore_app.bna.web.routes._helpers import _city_dir
    from bikescore_app.engine.db import get_connection

    city_dir = _city_dir(request, slug)
    db_path = city_dir / ".bikescore" / "metadata.db"
    conn = get_connection(db_path)
    try:
        name = generate_run_name(slug, conn)
    finally:
        conn.close()
    return {"name": name}


# ── GET /api/cities/{slug}/runs/check-name ───────────────────────────────────

@router.get("/cities/{slug}/runs/check-name")
async def check_run_name(slug: str, name: str, request: Request) -> dict:
    """Return {available: bool} for the given name within the city."""
    from bikescore_app.bna.web.routes._helpers import _city_dir
    from bikescore_app.engine.db import get_connection

    city_dir = _city_dir(request, slug)
    db_path = city_dir / ".bikescore" / "metadata.db"
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM run_manifests WHERE city_slug = ? AND name = ?",
            (slug, name),
        ).fetchone()
    finally:
        conn.close()
    return {"available": row is None}


# ── POST /api/cities/{slug}/run ───────────────────────────────────────────────

@router.post("/cities/{slug}/run", response_model=RunStartResponse)
async def start_run(slug: str, body: RunRequest, request: Request) -> RunStartResponse:
    """Start a pipeline run for a city. Returns run_id immediately."""
    return await start_run_handler(slug, body, request)


# ── GET /api/cities/{slug}/runs ───────────────────────────────────────────────

@router.get("/cities/{slug}/runs")
async def list_city_runs(
    slug: str,
    request: Request,
    dataset_id: str | None = None,
    pipeline_version: str | None = None,
    status: str | None = None,
    tag: str | None = None,
) -> list[dict]:
    """Return runs for a city with optional filters, most-recent first."""
    project_root: Path = request.app.state.project_root
    svc = _run_service(request, slug)

    runs: dict[str, dict] = {}

    try:
        manifests = svc.list_runs(status=status, tag=tag, dataset_id=dataset_id)
        for m in manifests:
            stages = svc.get_run_stages(m.run_id)
            runs[m.run_id] = {
                "run_id": m.run_id,
                "city_slug": slug,
                "run_name": m.name,
                "started_at": m.created_at.isoformat(),
                "updated_at": (m.completed_at or m.created_at).isoformat(),
                "status": m.status,
                "progress": 1.0 if m.status in ("completed", "complete") else 0.0,
                "intent": None,
                "has_log": (project_root / slug / "runs" / f"{m.run_id}.log").exists(),
                "dataset_id": _run_dataset_id(svc, m.run_id),
                "pipeline_version": _bikescore_version(),
                "protected": m.protected,
                "stage_count": len(stages),
            }
    except Exception:
        pass

    return sorted(runs.values(), key=lambda r: r["started_at"], reverse=True)


# ── GET /api/cities/{slug}/runs/compare (must be before /{run_id}) ──────────

@router.get("/cities/{slug}/runs/compare", response_model=RunComparisonResponse)
async def compare_runs(
    slug: str, run_a: str, run_b: str, request: Request
) -> RunComparisonResponse:
    """Compare two runs' stage hashes and workspace snapshots."""
    svc = _run_service(request, slug)
    try:
        diff = svc.compare_runs(run_a, run_b)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return RunComparisonResponse(
        run_id_a=run_a,
        run_id_b=run_b,
        config_diff=[
            DiffEntryResponse(
                stage=d.get("stage") or "",
                param_key=d["param_key"],
                old_value=d.get("run_a"),
                new_value=d.get("run_b"),
            )
            for d in diff["config_diff"]
        ],
        output_diff=diff["stage_diff"],
    )


# ── GET /api/cities/{slug}/runs/compare/spatial ─────────────────────────────

@router.get("/cities/{slug}/runs/compare/spatial")
async def compare_runs_spatial(slug: str, run_a: str, run_b: str, request: Request) -> dict:
    """Return a GeoJSON FeatureCollection of per-segment stress deltas between two runs."""
    import geopandas as gpd

    from bikescore_app.bna.export_context import StageOutputNotFoundError, resolve_stage_dir

    city_dir = _city_dir(request, slug)

    try:
        dir_a = resolve_stage_dir(city_dir, "stress", run_a)
        dir_b = resolve_stage_dir(city_dir, "stress", run_b)
    except StageOutputNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    path_a = dir_a / "stress.parquet"
    path_b = dir_b / "stress.parquet"
    if not path_a.exists() or not path_b.exists():
        raise HTTPException(status_code=404, detail="stress.parquet not found for one or both runs")

    gdf_a = gpd.read_parquet(path_a)
    gdf_b = gpd.read_parquet(path_b)

    merged = gdf_a[["road_id", "geometry", "ft_seg_stress", "tf_seg_stress"]].merge(
        gdf_b[["road_id", "ft_seg_stress", "tf_seg_stress"]],
        on="road_id",
        suffixes=("_a", "_b"),
    )
    merged["stress_a"] = merged[["ft_seg_stress_a", "tf_seg_stress_a"]].max(axis=1)
    merged["stress_b"] = merged[["ft_seg_stress_b", "tf_seg_stress_b"]].max(axis=1)
    merged["delta"] = merged["stress_b"] - merged["stress_a"]
    merged["delta_class"] = merged["delta"].apply(
        lambda d: "improved" if d < 0 else ("worsened" if d > 0 else "unchanged")
    )

    out = gpd.GeoDataFrame(
        merged[["road_id", "delta_class", "stress_a", "stress_b", "geometry"]],
        geometry="geometry",
        crs=gdf_a.crs,
    ).to_crs(4326)

    return json.loads(out.to_json())


# ── GET /api/cities/{slug}/runs/{run_id}/geojson/{layer} ─────────────────────
#
# Run-scoped, on-demand display geometry (design-review D6). Resolves the layer's
# source stage output(s) for THIS run via resolve_stage_dir and reuses export's
# GeoDataFrame builders (the same builders `export bundle` writes to files), then
# serializes to GeoJSON in the response. Decouples the web map from `exports/`:
# a completed run renders immediately, run-scoped, with no manual export.

# Display layer -> export target name. The target's `build(ctx)` reuses the
# export GDF builders; results are content-addressed (immutable per stage hash).
_LAYER_TARGETS: dict[str, str] = {
    "boundary": "boundary",
    "census_blocks": "neighborhood_census_blocks",
    "ways": "stress",
    "intersections": "intersections",
    "destinations": "destinations",
}

# In-process cache keyed by the content signature of the layer's source stages
# (stage hashes / dataset paths). Outputs are content-addressed and immutable,
# so two runs sharing a stage share the cached GeoJSON. Bounded LRU.
from collections import OrderedDict as _OrderedDict  # noqa: E402

_GEOJSON_CACHE: _OrderedDict[str, dict] = _OrderedDict()
_GEOJSON_CACHE_MAX = 64


def _geojson_signature(city_dir: Path, run_id: str, target) -> str:
    """Content signature for `target` in `run_id`: each required stage's hash
    (or dataset path). Raises StageOutputNotFoundError if a required stage was
    not computed as part of this run."""
    from bikescore_app.bna.export_context import StageOutputNotFoundError, resolve_dataset_path
    from bikescore_app.bna.services.stage_service import StageService

    svc = StageService(city_dir)
    parts: list[str] = []
    for req in target.requires:
        if req.startswith("dataset:"):
            role = req.split(":", 1)[1]
            parts.append(f"{req}={resolve_dataset_path(city_dir, run_id, role)}")
        else:
            versions = svc.list_stages(run_id=run_id, stage_name=req)
            if not versions:
                raise StageOutputNotFoundError(
                    f"stage {req!r} was not computed as part of run {run_id!r}."
                )
            parts.append(f"{req}={versions[0].stage_hash}")
    return f"{target.name}|" + "|".join(parts)


def _json_safe_properties(gdf):
    """Coerce non-JSON-native property cells so ``GeoDataFrame.to_json`` succeeds.

    Parquet list columns (e.g. destination ``blockid20``) round-trip into pandas as
    numpy ``ndarray`` cells, which ``json.dumps`` cannot serialize. Convert ndarray
    cells in the (non-geometry) object columns to plain lists in place."""
    import numpy as np

    geom_col = gdf.geometry.name
    for col in gdf.columns:
        if col == geom_col or gdf[col].dtype != object:
            continue
        if gdf[col].map(lambda v: isinstance(v, np.ndarray)).any():
            gdf[col] = gdf[col].map(
                lambda v: v.tolist() if isinstance(v, np.ndarray) else v
            )
    return gdf


def _target_result_to_featurecollection(result, target) -> dict:
    """Reproject to WGS84 and serialize a build() result to a GeoJSON
    FeatureCollection dict. Fan-out results (a dict of GeoDataFrames, e.g.
    destinations) are merged into one collection with a `dest_type` property."""
    import geopandas as gpd
    import pandas as pd

    from bikescore_app.bna.export_context import _to_wgs84

    if target.fan_out:
        assert isinstance(result, dict)
        frames = []
        for key, gdf in result.items():
            if gdf is None or gdf.empty:
                continue
            gdf = _to_wgs84(gdf).copy()
            gdf["dest_type"] = key
            frames.append(gdf)
        if not frames:
            return {"type": "FeatureCollection", "features": []}
        merged = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")
        return json.loads(_json_safe_properties(merged).to_json())

    if result is None or len(result) == 0:
        return {"type": "FeatureCollection", "features": []}
    return json.loads(_json_safe_properties(_to_wgs84(result).copy()).to_json())


@router.get("/cities/{slug}/runs/{run_id}/geojson/{layer}")
async def run_geojson(slug: str, run_id: str, layer: str, request: Request) -> dict:
    """Return a run-scoped GeoJSON FeatureCollection for a display layer."""
    import bikescore.stages  # noqa: F401 — ensure export targets are registered

    from bikescore_app.bna.export_context import (
        _EXPORT_TARGETS,
        NoRunsFoundError,
        StageOutputNotFoundError,
        build_export_context,
    )

    city_dir = _city_dir(request, slug)

    target_name = _LAYER_TARGETS.get(layer)
    if target_name is None:
        raise HTTPException(
            status_code=404,
            detail=f"unknown layer {layer!r}; expected one of {sorted(_LAYER_TARGETS)}",
        )
    target = _EXPORT_TARGETS[target_name]

    try:
        signature = _geojson_signature(city_dir, run_id, target)
    except StageOutputNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    cached = _GEOJSON_CACHE.get(signature)
    if cached is not None:
        _GEOJSON_CACHE.move_to_end(signature)
        return cached

    try:
        ctx = build_export_context(city_dir, run_id)
        result = target.build(ctx)
    except (StageOutputNotFoundError, NoRunsFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    fc = _target_result_to_featurecollection(result, target)

    _GEOJSON_CACHE[signature] = fc
    _GEOJSON_CACHE.move_to_end(signature)
    while len(_GEOJSON_CACHE) > _GEOJSON_CACHE_MAX:
        _GEOJSON_CACHE.popitem(last=False)
    return fc


# ── GET /api/cities/{slug}/runs/{run_id} ─────────────────────────────────────

@router.get("/cities/{slug}/runs/{run_id}", response_model=RunManifestResponse)
async def get_run(slug: str, run_id: str, request: Request) -> RunManifestResponse:
    """Return the manifest for a run."""
    svc = _run_service(request, slug)

    try:
        manifest = svc.get_run(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    stages = svc.get_run_stages(run_id)
    datasets = svc.get_run_datasets(run_id)
    return _manifest_to_response(manifest, stages=stages, datasets=datasets)


# ── GET /api/cities/{slug}/runs/{run_id}/stages ──────────────────────────────

@router.get("/cities/{slug}/runs/{run_id}/stages", response_model=list[ComputedStageResponse])
async def get_run_stages(slug: str, run_id: str, request: Request) -> list[ComputedStageResponse]:
    """Return ComputedStage metadata for each stage in the run."""
    svc = _run_service(request, slug)
    stage_svc = _stage_service(request, slug)
    try:
        run_stages = svc.get_run_stages(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    result = []
    for rs in run_stages:
        try:
            result.append(_stage_to_response(stage_svc.get_stage(rs.stage_hash)))
        except StageNotFoundError:
            continue
    return result



# ── PATCH /api/cities/{slug}/runs/{run_id}/name ──────────────────────────────

@router.patch("/cities/{slug}/runs/{run_id}/name", status_code=204)
async def rename_run(slug: str, run_id: str, body: RunNameRequest, request: Request) -> None:
    """Rename a run."""
    svc = _run_service(request, slug)
    try:
        svc.get_run(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    conn = svc._conn()
    try:
        conn.execute("UPDATE run_manifests SET name = ? WHERE run_id = ?", (body.name, run_id))
        conn.commit()
    finally:
        conn.close()


# ── POST /api/cities/{slug}/runs/{run_id}/protect ────────────────────────────

@router.post("/cities/{slug}/runs/{run_id}/protect", status_code=204)
async def protect_run(slug: str, run_id: str, request: Request):
    """Mark a run as protected (cannot be deleted)."""
    svc = _run_service(request, slug)
    try:
        svc.protect(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    from fastapi.responses import Response
    return Response(status_code=204)


# ── DELETE /api/cities/{slug}/runs/{run_id}/protect ──────────────────────────

@router.delete("/cities/{slug}/runs/{run_id}/protect", status_code=204)
async def unprotect_run(slug: str, run_id: str, request: Request):
    """Remove protection from a run."""
    svc = _run_service(request, slug)
    try:
        svc.unprotect(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    from fastapi.responses import Response
    return Response(status_code=204)


# ── POST /api/cities/{slug}/runs/{run_id}/tags ───────────────────────────────

@router.post("/cities/{slug}/runs/{run_id}/tags", status_code=204)
async def tag_run(slug: str, run_id: str, body: TagsRequest, request: Request):
    """Replace the tag list on a run."""
    svc = _run_service(request, slug)
    try:
        svc.tag(run_id, body.tags)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    from fastapi.responses import Response
    return Response(status_code=204)


# ── DELETE /api/cities/{slug}/runs/{run_id} ──────────────────────────────────

@router.delete("/cities/{slug}/runs/{run_id}", response_model=DeletionSummaryResponse)
async def delete_run(
    slug: str, run_id: str, request: Request
) -> DeletionSummaryResponse:
    """Delete a run manifest and its exclusively-referenced computed stages."""
    svc = _run_service(request, slug)
    try:
        svc.delete_run(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    except RunProtectedError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return DeletionSummaryResponse(runs_deleted=1)


# ── GET /api/cities/{slug}/runs/{run_id}/log ─────────────────────────────────

@router.get("/cities/{slug}/runs/{run_id}/log")
async def get_run_log(slug: str, run_id: str, request: Request) -> dict:
    """Return the persisted log for a run as a list of lines."""
    project_root: Path = request.app.state.project_root

    log_path = project_root / slug / "runs" / f"{run_id}.log"
    if not log_path.exists():
        return {"lines": []}
    try:
        raw_lines = log_path.read_text(encoding="utf-8").splitlines()
        parsed = []
        for raw in raw_lines:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                parsed.append({
                    "level": obj.get("level", "INFO"),
                    "msg": obj.get("msg", raw),
                    "stage": obj.get("stage"),
                })
            except Exception:
                parsed.append({"level": "INFO", "msg": raw, "stage": None})
        return {"lines": parsed}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not read log: {e}")


# ── POST /api/cities/{slug}/runs/{run_id}/stop ───────────────────────────────

@router.post("/cities/{slug}/runs/{run_id}/stop")
async def stop_run(slug: str, run_id: str, request: Request) -> dict:
    """Request abort of an active run.

    The current engine has no in-flight cancellation hook; this marks the run
    as failed in run_manifests. A background thread that is already executing
    a stage will run that stage to completion before the next status check.
    """
    svc = _run_service(request, slug)
    try:
        svc.stop_run(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    except RunNotActiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"status": "abort_requested", "run_id": run_id}


# ── GET /api/cities/{slug}/runs/{run_id}/stages/{stage} (kept for compat) ───

@router.get("/cities/{slug}/runs/{run_id}/stages/{stage}")
async def get_run_stage_meta(slug: str, run_id: str, stage: str, request: Request) -> dict:
    """Return meta.json for the stage version used in a run."""
    city_dir = _city_dir(request, slug)
    svc = _run_service(request, slug)

    try:
        run_stages = svc.get_run_stages(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    stage_entry = next((rs for rs in run_stages if rs.stage_name == stage), None)
    if stage_entry is None:
        raise HTTPException(status_code=404, detail=f"Stage '{stage}' not found in run '{run_id}'")

    try:
        cs = _stage_service(request, slug).get_stage(stage_entry.stage_hash)
    except StageNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Stage output not found (hash={stage_entry.stage_hash})"
        )

    meta_path = city_dir / cs.output_directory / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="meta.json not found")

    try:
        return json.loads(meta_path.read_text())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read meta.json: {exc}")
