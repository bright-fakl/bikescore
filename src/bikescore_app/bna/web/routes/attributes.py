"""Attribute routes — scenario-scoped CRUD + city-scoped read (Phase 33c)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from bikescore_app.bna.web.routes._helpers import _city_dir

router = APIRouter()


def _project_root(request: Request) -> Path:
    return request.app.state.project_root


class AttributeRequest(BaseModel):
    name: str
    applied_after: str | None = None  # deprecated (Phase 34i); accepted but ignored
    extra_tags: list[str] = []
    after: list[str] = []
    description: str | None = None
    # Exactly one of ``osm_tag`` (primary raw-tag attribute, Phase 35g) or ``compute``
    # (DSL DecisionAttribute) must be present; see ``_attribute_from_request``.
    osm_tag: str | None = None
    compute: dict | None = None  # {passes: [...]}


def _attribute_from_request(body: AttributeRequest) -> Any:
    """Build a ``DecisionAttribute`` from the request body.

    Accepts both the *canonical* Decision form the structured RuleBuilder emits
    (Phase 35k — ``passes`` each carrying a ``table`` with list-form ``when``) and
    the terse authored form. ``DecisionAttribute.from_dict`` dispatches on shape;
    routing through it (rather than ``load_decision`` directly, which only
    understands the terse form and would silently drop a canonical ``table``'s
    rules) keeps the builder's output lossless.
    """
    from bikescore.attributes import DecisionAttribute, PrimaryAttribute
    if body.osm_tag is not None:
        # Primary raw-OSM-tag attribute (Phase 35g): loaded by Parse, no decision.
        if body.compute:
            raise ValueError("A primary attribute (osm_tag) must not also set compute.")
        return PrimaryAttribute(
            name=body.name,
            osm_tag=body.osm_tag,
            after=tuple(body.after),
            description=body.description or "",
        )
    if not body.compute:
        raise ValueError("An attribute must declare either 'osm_tag' or 'compute'.")
    return DecisionAttribute.from_dict({
        "name": body.name,
        "extra_tags": list(body.extra_tags),
        "after": list(body.after),
        "description": body.description or "",
        "compute": body.compute,
    })


def _validate_attribute_request(body: AttributeRequest) -> None:
    try:
        _attribute_from_request(body)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _build_attribute(body: AttributeRequest) -> Any:
    return _attribute_from_request(body)


def _load_scenario_content(project_root: Path, name: str) -> dict[str, Any]:
    from bikescore_app.bna.scenarios import get_scenario
    raw_text = get_scenario(project_root, name)
    if raw_text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    return yaml.safe_load(raw_text) or {}


@router.get("/scenarios/{name}/attributes")
async def get_scenario_attributes(name: str, request: Request) -> list[dict]:
    content = _load_scenario_content(_project_root(request), name)
    return content.get("attributes", [])


@router.get("/scenarios/{name}/attributes/effective")
async def get_scenario_attributes_effective(name: str, request: Request) -> dict:
    """Scenario attributes: ``{declared, effective}`` (mirrors the destinations endpoint).

    ``declared`` is the raw ``attributes`` list the scenario sets (the names it
    overrides); ``effective`` is the resolved attribute set after applying the scenario
    on the package defaults, so built-in attributes appear even on a sparse scenario,
    each tagged ``inherited`` (from the foundation) or ``overridden`` (declared here).
    """
    import bikescore.stages  # noqa: F401
    from bikescore.attributes import load_builtin_attributes
    from bikescore.config import BNAConfig

    from bikescore_app.bna.config_resolver import _apply_layer

    project_root = _project_root(request)
    content = _load_scenario_content(project_root, name)
    section = content.get("config") if isinstance(content.get("config"), dict) else content
    declared = section.get("attributes") or []
    declared_names = {d.get("name") for d in declared if isinstance(d, dict)}

    config = BNAConfig.with_defaults()
    layer = {k: v for k, v in section.items()
             if k not in ("type", "description", "version", "rule_sets")}
    try:
        _apply_layer(config, layer, {}, f"scenario:{name}", project_root)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cannot resolve scenario attributes: {exc}")

    builtin_names = {f.name for f in load_builtin_attributes()}
    effective = []
    if config.attributes is not None:
        for feat in sorted(config.attributes._attributes.values(), key=lambda f: f.name):
            effective.append({
                "name": feat.name,
                "origin": "overridden" if feat.name in declared_names else "inherited",
                "type": "built-in" if feat.name in builtin_names else "custom",
                "extra_tags": list(getattr(feat, "extra_tags", ()) or ()),
                "after": list(getattr(feat, "after", ()) or ()),
                "description": getattr(feat, "description", None),
                "osm_tag": getattr(feat, "osm_tag", None),
                "persist": bool(getattr(feat, "persist", True)),
            })
    return {"declared": declared, "effective": effective}


@router.post("/scenarios/{name}/attributes", status_code=201)
async def add_scenario_attribute(name: str, body: AttributeRequest, request: Request) -> Response:
    _validate_attribute_request(body)
    project_root = _project_root(request)
    content = _load_scenario_content(project_root, name)

    attributes: list[dict] = content.get("attributes", [])
    if any(f.get("name") == body.name for f in attributes):
        raise HTTPException(
            status_code=409,
            detail=f"Attribute {body.name!r} already exists. Use PUT to update.",
        )
    attributes.append(_build_attribute(body).to_dict())
    content["attributes"] = attributes

    from bikescore_app.bna.scenarios import write_scenario
    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=201)


@router.put("/scenarios/{name}/attributes/{feat_name}", status_code=204)
async def update_scenario_attribute(
    name: str, feat_name: str, body: AttributeRequest, request: Request,
) -> Response:
    _validate_attribute_request(body)
    project_root = _project_root(request)
    content = _load_scenario_content(project_root, name)

    attributes: list[dict] = content.get("attributes", [])
    if not any(f.get("name") == feat_name for f in attributes):
        raise HTTPException(
            status_code=404,
            detail=f"Attribute {feat_name!r} not in scenario {name!r}",
        )
    attributes = [f for f in attributes if f.get("name") != feat_name]
    attributes.append(_build_attribute(body).to_dict())
    content["attributes"] = attributes

    from bikescore_app.bna.scenarios import write_scenario
    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.delete("/scenarios/{name}/attributes/{feat_name}", status_code=204)
async def delete_scenario_attribute(name: str, feat_name: str, request: Request) -> Response:
    project_root = _project_root(request)
    content = _load_scenario_content(project_root, name)

    attributes: list[dict] = content.get("attributes", [])
    filtered = [f for f in attributes if f.get("name") != feat_name]
    if len(filtered) == len(attributes):
        raise HTTPException(
            status_code=404,
            detail=f"Attribute {feat_name!r} not in scenario {name!r}",
        )
    content["attributes"] = filtered

    from bikescore_app.bna.scenarios import write_scenario
    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.get("/cities/{slug}/attributes")
async def get_city_attributes(slug: str, request: Request) -> list[dict]:
    from bikescore.attributes import load_builtin_attributes

    from bikescore_app.bna.config_resolver import resolve_config

    city_dir = _city_dir(request, slug)
    config, _ = resolve_config(city_dir)
    if config.attributes is None:
        return []

    builtin_names = {f.name for f in load_builtin_attributes()}

    result = []
    for feat in sorted(config.attributes._attributes.values(), key=lambda f: f.name):
        result.append({
            "name": feat.name,
            "type": "built-in" if feat.name in builtin_names else "custom",
            "after": list(getattr(feat, "after", ()) or ()),
            "extra_tags": list(getattr(feat, "extra_tags", ()) or ()),
            "description": getattr(feat, "description", None),
            "osm_tag": getattr(feat, "osm_tag", None),
            "persist": bool(getattr(feat, "persist", True)),
        })
    return result


# ── Phase 34k — bulk attribute-list PUT + built-in attribute metadata ─────────────


@router.put("/scenarios/{name}/attributes", status_code=204)
async def put_scenario_attributes(name: str, body: list[dict], request: Request) -> Response:
    """Replace the scenario's whole attribute list (DecisionAttribute DSL as JSON).

    Each entry is validated by reconstructing a ``DecisionAttribute`` (the ``to_dict``
    form ``GET /scenarios/{name}/attributes`` returns), so a malformed attribute is
    rejected (422) before anything is written.
    """
    from bikescore.attributes import attribute_from_dict

    from bikescore_app.bna.scenarios import write_scenario

    project_root = _project_root(request)
    content = _load_scenario_content(project_root, name)

    rebuilt: list[dict] = []
    seen: set[str] = set()
    for raw in body:
        try:
            feat = attribute_from_dict(raw)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid attribute: {exc}")
        if feat.name in seen:
            raise HTTPException(status_code=409, detail=f"Duplicate attribute {feat.name!r}")
        seen.add(feat.name)
        rebuilt.append(feat.to_dict())
    content["attributes"] = rebuilt

    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.get("/attributes/builtin")
async def list_builtin_attributes() -> list[dict]:
    """Built-in attribute metadata for the attribute-editor picker (global, no city)."""
    from bikescore.attributes import load_builtin_attributes

    return [
        {
            "name": f.name,
            "type": "built-in",
            "after": list(getattr(f, "after", ()) or ()),
            "extra_tags": list(getattr(f, "extra_tags", ()) or ()),
            "description": getattr(f, "description", None),
            "osm_tag": getattr(f, "osm_tag", None),
            "persist": bool(getattr(f, "persist", True)),
        }
        for f in load_builtin_attributes()
    ]
