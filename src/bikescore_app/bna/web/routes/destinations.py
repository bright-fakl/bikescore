"""Destinations routes — catalog listing, effective registry, scenario/city-config editing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from bikescore_app.bna.web.routes._helpers import _city_dir

router = APIRouter()


def _apply_destinations_patch(content: dict, body: ScenarioDestinationsRequest) -> None:
    """Set/replace/clear a scenario's ``destinations`` field from an editor patch.

    Shared by the city-scoped (Phase 33b) and top-level (Phase 34k) destinations
    editors so the catalog/replace/types interpretation can never diverge.
    """
    if body.catalog is None and body.replace is None and body.types is None:
        content.pop("destinations", None)
    elif body.catalog is not None:
        content["destinations"] = body.catalog
    elif body.replace is True and body.types is not None:
        content["destinations"] = {"replace": True, "types": body.types}
    elif body.types is not None:
        content["destinations"] = body.types


def _project_root(request: Request) -> Path:
    return request.app.state.project_root


@router.get("/destinations/catalogs")
async def list_destination_catalogs_global(request: Request) -> list[dict]:
    """List bundled + project-level destination catalogs (no city context required)."""
    from bikescore_app.bna.scenarios import list_catalogs_detailed
    return list_catalogs_detailed(_project_root(request), city_dir=None)


@router.get("/cities/{slug}/destinations/catalogs")
async def list_destination_catalogs(slug: str, request: Request) -> list[dict]:
    """List destination catalogs including city-scoped overrides."""
    city_dir = _city_dir(request, slug)
    from bikescore_app.bna.scenarios import list_catalogs_detailed
    return list_catalogs_detailed(_project_root(request), city_dir)


@router.get("/cities/{slug}/destinations/effective")
async def get_effective_destinations(slug: str, request: Request) -> list[dict]:
    """Effective destination registry after the scenario + city filter."""
    city_dir = _city_dir(request, slug)
    from bikescore_app.bna.config_resolver import resolve_config
    config, _ = resolve_config(city_dir)
    if config.destinations is None:
        return []
    source_catalog = config.destinations._source_name
    types = list(config.destinations._types.values())
    return [
        {
            "name": t.name,
            "display_name": t.display_name,
            "category": t.scoring_category,
            "enabled": t.enabled,
            "weight": t.category_weight,
            "source_catalog": source_catalog,
        }
        for t in types
    ]


class ScenarioDestinationsRequest(BaseModel):
    catalog: str | None = None
    replace: bool | None = None
    types: list[dict] | None = None


@router.put("/cities/{slug}/scenarios/{name}/destinations", status_code=204)
async def set_scenario_destinations(
    slug: str, name: str, body: ScenarioDestinationsRequest, request: Request,
) -> Response:
    """Patch the destinations field of a scenario."""
    project_root = _project_root(request)
    from bikescore_app.bna.scenarios import get_scenario, write_scenario

    raw_text = get_scenario(project_root, name)
    if raw_text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    content: dict[str, Any] = yaml.safe_load(raw_text) or {}

    _apply_destinations_patch(content, body)

    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.get("/cities/{slug}/city-config/destinations")
async def get_city_destination_filter(slug: str, request: Request) -> dict:
    """Read the city-level destinations include/exclude filter from bikescore.yaml."""
    city_dir = _city_dir(request, slug)
    from bikescore_app.bna.city_config import load_city_config
    config = load_city_config(city_dir)
    dest = config.destinations
    if dest is None:
        return {"filter_mode": "none", "types": []}
    if dest.include is not None:
        return {"filter_mode": "include", "types": dest.include}
    if dest.exclude is not None:
        return {"filter_mode": "exclude", "types": dest.exclude}
    return {"filter_mode": "none", "types": []}


class CityDestinationFilterRequest(BaseModel):
    filter_mode: str
    types: list[str]


@router.patch("/cities/{slug}/city-config/destinations", status_code=204)
async def set_city_destination_filter(
    slug: str, body: CityDestinationFilterRequest, request: Request,
) -> Response:
    """Write destinations.exclude / destinations.include to bikescore.yaml."""
    city_dir = _city_dir(request, slug)
    if body.filter_mode not in ("include", "exclude", "none"):
        raise HTTPException(
            status_code=422, detail="filter_mode must be include, exclude, or none"
        )

    from bikescore_app.bna.city_config import DestinationFilter, load_city_config, save_city_config

    config = load_city_config(city_dir)
    if body.filter_mode == "none":
        config.destinations = None
    elif body.filter_mode == "include":
        config.destinations = DestinationFilter(include=body.types or None)
    else:
        config.destinations = DestinationFilter(exclude=body.types or None)

    save_city_config(city_dir, config)
    return Response(status_code=204)


# ── Phase 34k — top-level scenario destinations + single-catalog detail ───────


def _load_scenario_dict(project_root: Path, name: str) -> dict[str, Any]:
    from bikescore_app.bna.scenarios import get_scenario

    text = get_scenario(project_root, name)
    if text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    content = yaml.safe_load(text) or {}
    if not isinstance(content, dict):
        raise HTTPException(status_code=422, detail="Scenario must be a YAML mapping.")
    return content


@router.get("/scenarios/{name}/destinations")
async def get_scenario_destinations(name: str, request: Request) -> dict:
    """Scenario destinations: ``{declared, effective}``.

    ``declared`` is the raw ``destinations`` value the scenario sets (catalog name,
    a type list, a ``{replace, types}`` block, or ``null`` when inherited);
    ``effective`` is the resolved type list after applying the scenario on defaults.
    """
    import bikescore.stages  # noqa: F401
    from bikescore.config import BNAConfig

    from bikescore_app.bna.config_resolver import _apply_layer

    project_root = _project_root(request)
    content = _load_scenario_dict(project_root, name)
    section = content.get("config") if isinstance(content.get("config"), dict) else content
    declared = section.get("destinations")

    config = BNAConfig.with_defaults()
    layer = {k: v for k, v in section.items()
             if k not in ("type", "description", "version", "rule_sets")}
    try:
        _apply_layer(config, layer, {}, f"scenario:{name}", project_root)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cannot resolve scenario destinations: {exc}")

    effective = []
    if config.destinations is not None:
        for t in config.destinations._types.values():
            effective.append({
                "name": t.name,
                "display_name": t.display_name,
                "category": t.scoring_category,
                "enabled": t.enabled,
                "weight": t.category_weight,
            })
    return {"declared": declared, "effective": effective}


@router.put("/scenarios/{name}/destinations", status_code=204)
async def set_scenario_destinations_top(
    name: str, body: ScenarioDestinationsRequest, request: Request,
) -> Response:
    """Top-level (non-city) variant of the scenario destinations editor."""
    project_root = _project_root(request)
    from bikescore_app.bna.scenarios import write_scenario

    content = _load_scenario_dict(project_root, name)
    _apply_destinations_patch(content, body)

    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.get("/destinations/catalog/{name}")
async def get_destination_catalog(name: str, request: Request) -> dict:
    """Single catalog's destination type list, for the catalog picker (global)."""
    from bikescore.destinations import DestinationRegistry

    try:
        reg = DestinationRegistry.from_catalog(name, _project_root(request))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {
        "name": name,
        "types": [t.to_dict() for t in reg._types.values()],
    }


# ── Phase 35a — catalog authoring (create / edit / delete) ───────────────────


class CatalogWriteRequest(BaseModel):
    """Editor payload for catalog create (name in body) / replace (name in path)."""

    name: str | None = None
    description: str | None = None
    types: list[dict[str, Any]]


def _create_catalog(request: Request, body: CatalogWriteRequest, city_dir: Path | None) -> str:
    from bikescore.destinations import catalog_source, save_catalog

    project_root = _project_root(request)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Catalog name is required")
    existing = catalog_source(project_root, name, city_dir)
    if existing is not None:
        reserved = " (bundled name is reserved)" if existing == "bundled" else ""
        raise HTTPException(
            status_code=409,
            detail=f"Catalog {name!r} already exists{reserved}; choose a unique name",
        )
    try:
        save_catalog(
            project_root, name, body.types, city_dir=city_dir,
            description=body.description or "", create=True,
        )
    except FileExistsError:
        raise HTTPException(status_code=409, detail=f"Catalog {name!r} already exists")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return name


def _replace_catalog(
    request: Request, name: str, body: CatalogWriteRequest, city_dir: Path | None
) -> None:
    from bikescore.destinations import catalog_source, save_catalog

    project_root = _project_root(request)
    source = catalog_source(project_root, name, city_dir)
    if source == "bundled":
        raise HTTPException(status_code=403, detail=f"Catalog {name!r} is bundled (read-only)")
    if source is None:
        raise HTTPException(status_code=404, detail=f"Catalog {name!r} not found")
    try:
        save_catalog(
            project_root, name, body.types, city_dir=city_dir,
            description=body.description or "", create=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _delete_catalog(request: Request, name: str, city_dir: Path | None) -> None:
    from bikescore.destinations import (
        catalog_source,
        delete_catalog,
        scenarios_referencing_catalog,
    )

    project_root = _project_root(request)
    source = catalog_source(project_root, name, city_dir)
    if source == "bundled":
        raise HTTPException(status_code=403, detail=f"Catalog {name!r} is bundled (read-only)")
    if source is None:
        raise HTTPException(status_code=404, detail=f"Catalog {name!r} not found")
    refs = scenarios_referencing_catalog(project_root, name)
    if refs:
        raise HTTPException(
            status_code=409,
            detail=f"Catalog {name!r} is referenced by scenario(s): {', '.join(refs)}",
        )
    try:
        delete_catalog(project_root, name, city_dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def _load_catalog_edit(request: Request, name: str, city_dir: Path | None) -> dict:
    from bikescore.destinations import load_catalog_for_edit

    try:
        return load_catalog_for_edit(_project_root(request), name, city_dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# Global (project-level) catalog authoring


@router.get("/destinations/catalog/{name}/edit")
async def get_destination_catalog_edit(name: str, request: Request) -> dict:
    """Editor view of a catalog: ``{name, source, editable, description, types}``."""
    return _load_catalog_edit(request, name, None)


@router.post("/destinations/catalogs", status_code=201)
async def create_destination_catalog(body: CatalogWriteRequest, request: Request) -> dict:
    """Create a project-level destination catalog."""
    name = _create_catalog(request, body, None)
    return {"name": name}


@router.put("/destinations/catalog/{name}", status_code=204)
async def replace_destination_catalog(
    name: str, body: CatalogWriteRequest, request: Request,
) -> Response:
    """Replace a project-level catalog's types/matchers (bundled → 403)."""
    _replace_catalog(request, name, body, None)
    return Response(status_code=204)


@router.delete("/destinations/catalog/{name}", status_code=204)
async def delete_destination_catalog(name: str, request: Request) -> Response:
    """Delete a project-level catalog (bundled → 403; referenced → 409)."""
    _delete_catalog(request, name, None)
    return Response(status_code=204)


# City-scoped catalog authoring (mirrors the global endpoints)


@router.get("/cities/{slug}/destinations/catalog/{name}/edit")
async def get_city_destination_catalog_edit(slug: str, name: str, request: Request) -> dict:
    return _load_catalog_edit(request, name, _city_dir(request, slug))


@router.post("/cities/{slug}/destinations/catalogs", status_code=201)
async def create_city_destination_catalog(
    slug: str, body: CatalogWriteRequest, request: Request,
) -> dict:
    name = _create_catalog(request, body, _city_dir(request, slug))
    return {"name": name}


@router.put("/cities/{slug}/destinations/catalog/{name}", status_code=204)
async def replace_city_destination_catalog(
    slug: str, name: str, body: CatalogWriteRequest, request: Request,
) -> Response:
    _replace_catalog(request, name, body, _city_dir(request, slug))
    return Response(status_code=204)


@router.delete("/cities/{slug}/destinations/catalog/{name}", status_code=204)
async def delete_city_destination_catalog(
    slug: str, name: str, request: Request,
) -> Response:
    _delete_catalog(request, name, _city_dir(request, slug))
    return Response(status_code=204)
