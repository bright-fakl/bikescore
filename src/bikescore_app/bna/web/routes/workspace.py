"""Workspace/config endpoints: GET/PUT /api/cities/{slug}/workspace/...

Backed by the layered config model (bikescore.yaml + scenarios). The full editing
UI (city file, scenario library, DSL rule-builder) is rebuilt in Phase 30g; these
routes are kept minimal and importable.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from bikescore_app.bna.web.routes._helpers import _city_dir, _ops, _workspace_to_response
from bikescore_app.bna.web.schemas import (
    DiffEntryResponse,
    WorkspaceParamsSchemaResponse,
    WorkspaceResponse,
    WorkspaceSetDatasetRequest,
    WorkspaceSetParamsRequest,
)

router = APIRouter()


@router.get("/cities/{slug}/workspace", response_model=WorkspaceResponse)
async def get_workspace(slug: str, request: Request) -> WorkspaceResponse:
    """Return the city's effective layered config."""
    city_dir = _city_dir(request, slug)
    return _workspace_to_response(city_dir)


@router.put("/cities/{slug}/workspace/dataset", status_code=204)
async def set_workspace_dataset(
    slug: str, body: WorkspaceSetDatasetRequest, request: Request
) -> Response:
    """Set the active dataset id in bikescore.yaml."""
    city_dir = _city_dir(request, slug)
    _ops(city_dir).set_active_dataset(body.dataset_id)
    return Response(status_code=204)


@router.put("/cities/{slug}/workspace/params", status_code=204)
async def set_workspace_params(
    slug: str, body: WorkspaceSetParamsRequest, request: Request
) -> Response:
    """Batch-set scalar city overrides in bikescore.yaml.

    City overrides are scalar-only (locale facts). Rulesets/destinations belong to
    scenarios and are rejected by the city-config validator.
    """
    city_dir = _city_dir(request, slug)
    ops = _ops(city_dir)
    try:
        for namespace, kv in body.params.items():
            for key, value in kv.items():
                ops.set_param(namespace, key, value)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return Response(status_code=204)




@router.get("/cities/{slug}/workspace/params-schema", response_model=WorkspaceParamsSchemaResponse)
async def get_workspace_params_schema(slug: str, request: Request) -> WorkspaceParamsSchemaResponse:
    """Return the per-stage config slice schema from the effective config."""
    city_dir = _city_dir(request, slug)

    import bikescore.stages  # noqa: F401  ensure stages registered
    from bikescore.config import config_slice_for_stage

    from bikescore_app.bna.config_resolver import resolve_config
    from bikescore_app.bna.pipeline_registry import pipeline_order
    from bikescore_app.bna.web.routes._helpers import _strip_rulesets

    try:
        config, _ = resolve_config(city_dir)
        schema: dict[str, dict] = {}
        for stage in pipeline_order():
            config_slice = config_slice_for_stage(config, stage)
            if config_slice:
                stripped = _strip_rulesets(config_slice)
                if stripped:
                    schema[stage] = stripped
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load schema: {exc}")
    return WorkspaceParamsSchemaResponse(stages=schema)


@router.get("/cities/{slug}/workspace/diff")
async def workspace_diff(
    slug: str, run_id: str, request: Request
) -> list[DiffEntryResponse]:
    """Diff the city's current effective config against a past run's config snapshot."""
    city_dir = _city_dir(request, slug)

    import bikescore.stages  # noqa: F401

    from bikescore_app.bna.config_resolver import effective_stage_params, resolve_config
    from bikescore_app.bna.pipeline_registry import pipeline_order
    from bikescore_app.bna.services.run_service import RunNotFoundError, RunService

    try:
        run = RunService(city_dir).get_run(run_id)
    except RunNotFoundError:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")

    stages = pipeline_order()
    config, _ = resolve_config(city_dir)
    current = effective_stage_params(config, stages)
    base = run.config_snapshot.get("params", {})

    diffs: list[DiffEntryResponse] = []
    for stage in sorted(set(current) | set(base)):
        cur = current.get(stage, {})
        bas = base.get(stage, {})
        for key in sorted(set(cur) | set(bas)):
            if cur.get(key) != bas.get(key):
                diffs.append(
                    DiffEntryResponse(
                        stage=stage, param_key=key,
                        old_value=bas.get(key), new_value=cur.get(key),
                    )
                )
    return diffs
