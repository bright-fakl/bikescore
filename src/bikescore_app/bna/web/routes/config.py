"""Config endpoints: workspace get/put; config-template load/import.

City pages own *config overrides only*. Rules belong to scenarios — the
city-scoped rule endpoints were removed in Phase 34j; the rule-builder operates
exclusively against scenario-scoped endpoints (see ``routes/scenario.py``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from bikescore_app.bna.web.routes._helpers import (
    _city_dir,
    _ops,
    _project_dir,
    _workspace_to_response,
)
from bikescore_app.bna.web.schemas import (
    LoadTemplateRequest,
    WorkspaceResponse,
    WorkspaceSetParamsRequest,
)

router = APIRouter()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ── /api/cities/{slug}/config (mapped to workspace) ──────────────────────────

@router.get("/cities/{slug}/config", response_model=WorkspaceResponse)
async def get_city_config(slug: str, request: Request) -> WorkspaceResponse:
    """Return current workspace for a city."""
    city_dir = _city_dir(request, slug)
    return _workspace_to_response(city_dir)


@router.put("/cities/{slug}/config", status_code=204)
async def put_city_config(
    slug: str, body: WorkspaceSetParamsRequest, request: Request
) -> Response:
    """Batch-set stage parameters in the workspace."""
    city_dir = _city_dir(request, slug)
    ops = _ops(city_dir)
    for stage, kv in body.params.items():
        for key, value in kv.items():
            ops.set_param(stage, key, value)
    return Response(status_code=204)


# ── Config template loading (kept from prior implementation) ──────────────────

@router.post("/cities/{slug}/config/load-template", status_code=204)
async def load_config_template(
    slug: str, body: LoadTemplateRequest, request: Request
) -> Response:
    """Restore rule files from the config slice stored in a stage version's meta.json."""
    _RULE_FIELDS: dict[tuple[str, str], str] = {
        ("stress", "segment_rules"): "stress_segment",
        ("stress", "intersection_rules"): "stress_intersection",
    }

    project_dir = _project_dir(request, slug)
    version_dir = project_dir / "stages" / body.stage / body.folder
    meta_path = version_dir / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Version not found")
    try:
        raw = json.loads(meta_path.read_text())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read meta.json: {exc}")

    config = raw.get("config") or {}
    if not config:
        raise HTTPException(status_code=404, detail="No config data in this version")

    rules_dir = project_dir / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for (section, field), api_name in _RULE_FIELDS.items():
        yaml_text = (config.get(section) or {}).get(field)
        if isinstance(yaml_text, str) and yaml_text.strip():
            _atomic_write(rules_dir / f"{api_name}.yaml", yaml_text)
            written += 1

    if written == 0:
        raise HTTPException(status_code=404, detail="No rule data found in this version's config")
    return Response(status_code=204)


@router.post("/cities/{slug}/config/import-defaults")
async def import_config_defaults(slug: str, request: Request) -> dict:
    """Overwrite rules/ with the current library defaults. Returns a diff."""
    from bikescore_app.bna.templates import _RULESET_SOURCE_MAP, get_default_ruleset_text

    project_dir = _project_dir(request, slug)
    rules_dir = project_dir / "rules"

    diffs: dict[str, dict] = {}
    for api_name in _RULESET_SOURCE_MAP:
        src_text = get_default_ruleset_text(api_name)
        if src_text is None:
            continue
        dst_path = rules_dir / f"{api_name}.yaml"
        old_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
        if src_text != old_text:
            diffs[api_name] = {"old": old_text, "new": src_text}
        _atomic_write(dst_path, src_text)

    return {"updated": list(diffs.keys()), "diffs": diffs}
