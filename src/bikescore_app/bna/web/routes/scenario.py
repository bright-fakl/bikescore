"""Scenario routes — global library CRUD + city-scoped apply/save (Phase 30g).

The scenario library is project-global (``project_root/scenarios/`` + bundled,
read-only). All logic reuses :mod:`bikescore_app.bna.scenarios` (same as ``cli/scenario.py``).

* list/show          — read the global library (bundled + user).
* create/edit/delete — manage *user* scenarios (bundled ones are read-only).
* rules/{ruleset}    — the DSL rule-builder save target: write one canonical
  Decision into a user scenario (creates it if missing).
* apply/save         — city-scoped: append to a city's stack / snapshot a city.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from bikescore.intersection_attributes import STRESS_REQUIRED_ATTRIBUTES
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from bikescore_app.bna.web.routes._helpers import _city_dir

router = APIRouter()


class ScenarioInfo(BaseModel):
    name: str
    source: str
    description: str
    type: str = "sparse"
    default: bool = False


class ScenarioContent(BaseModel):
    name: str
    content: str


class ScenarioActionRequest(BaseModel):
    name: str
    complete: bool = True  # True = type:complete frozen snapshot; False = type:sparse diff


class ScenarioCreateRequest(BaseModel):
    name: str
    content: str = ""  # raw YAML; empty -> {} with optional description
    description: str | None = None
    base: str | None = None  # source scenario when deriving (copy-to-edit); stamped as ``base:``


class ScenarioEditRequest(BaseModel):
    content: str  # raw YAML body of the scenario


class ScenarioRulesetRequest(BaseModel):
    decision: dict[str, Any]


def _project_root(request: Request) -> Path:
    return request.app.state.project_root


def _parse_yaml_dict(text: str) -> dict[str, Any]:
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid YAML: {exc}")
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="Scenario must be a YAML mapping.")
    return data


@router.get("/scenarios", response_model=list[ScenarioInfo])
async def list_scenarios_route(request: Request) -> list[ScenarioInfo]:
    from bikescore_app.bna.scenarios import list_scenarios
    return [ScenarioInfo(**s) for s in list_scenarios(_project_root(request))]


@router.get("/scenarios/{name}", response_model=ScenarioContent)
async def get_scenario_route(name: str, request: Request) -> ScenarioContent:
    from bikescore_app.bna.scenarios import get_scenario
    text = get_scenario(_project_root(request), name)
    if text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    return ScenarioContent(name=name, content=text)


@router.post("/scenarios", status_code=201, response_model=ScenarioContent)
async def create_scenario_route(body: ScenarioCreateRequest, request: Request) -> ScenarioContent:
    """Create a new *user* scenario from raw YAML (or an empty one)."""
    from bikescore_app.bna.scenarios import get_scenario, write_scenario

    project_root = _project_root(request)
    content = _parse_yaml_dict(body.content) if body.content.strip() else {}
    if body.description is not None:
        content["description"] = body.description
    # Derivation provenance (supplement M2): record the scenario this was copied from.
    if body.base is not None:
        content["base"] = body.base
    try:
        write_scenario(project_root, body.name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return ScenarioContent(name=body.name, content=get_scenario(project_root, body.name) or "")


@router.put("/scenarios/{name}", status_code=204)
async def edit_scenario_route(name: str, body: ScenarioEditRequest, request: Request) -> Response:
    """Overwrite a user scenario's YAML body."""
    from bikescore_app.bna.scenarios import write_scenario

    content = _parse_yaml_dict(body.content)
    try:
        write_scenario(_project_root(request), name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.put("/scenarios/{name}/rules/{ruleset}", status_code=204)
async def set_scenario_ruleset_route(
    name: str, ruleset: str, body: ScenarioRulesetRequest, request: Request
) -> Response:
    """Rule-builder save target: write a canonical Decision into a user scenario."""
    from bikescore.decision import decision_from_doc

    from bikescore_app.bna.scenarios import set_scenario_ruleset

    # Round-trip so a malformed decision is rejected (422) before it is persisted.
    # The rule-builder sends terse passes (loops/sets/lookups) or the canonical
    # ``{name, passes}`` form; ``decision_from_doc`` compiles either.
    try:
        decision_from_doc(body.decision)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid decision: {exc}")
    try:
        set_scenario_ruleset(_project_root(request), name, ruleset, body.decision)
    except ValueError as exc:
        # Unknown ruleset (e.g. functional_class, now an attribute) → 404, matching the
        # GET decision route and the editing catalog/validate endpoints (Phase 35n).
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(status_code=204)


def _jsonable(obj):
    """Coerce numpy / pandas scalars + nested containers to JSON-safe values."""
    import math

    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except Exception:
            return str(obj)
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


@router.get("/scenarios/{name}/rules/{ruleset}/decision")
async def get_scenario_rule_decision(name: str, ruleset: str, request: Request) -> dict:
    """Read a scenario's ruleset as a canonical Decision dict (+ provenance).

    The rule-builder load target. Mirrors the removed city-scoped ``/decision`` read
    (Phase 34j) but sources the ruleset from the named scenario: when the scenario
    defines the ruleset it is returned (``is_custom=True``, canonical rules preserved
    via ``Decision.from_dict``); otherwise the package default seeds the builder.
    """
    from bikescore.decision import decision_from_doc

    from bikescore_app.bna.config_resolver import _load_default_ruleset, _load_default_ruleset_doc
    from bikescore_app.bna.scenarios import get_scenario, get_scenario_ruleset

    project_root = _project_root(request)
    if get_scenario(project_root, name) is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    try:
        stored = get_scenario_ruleset(project_root, name, ruleset)
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Unknown ruleset {ruleset!r}")

    if stored is not None:
        # Phase 36a: the authored terse doc is stored verbatim — serve it as the
        # builder's edit target (no re-render). ``decision`` is the canonical view.
        decision = decision_from_doc(stored)
        edit_target = stored
        is_custom = True
    else:
        # Built-in seed: the authored source doc (real set names / sweeps / nesting),
        # not a canonical-derived snapshot — so a clone-and-edit preserves the source.
        decision = _load_default_ruleset(ruleset)
        edit_target = _load_default_ruleset_doc(ruleset)
        is_custom = False

    # Observed enum candidates: values referenced by clauses, per field — gives the
    # rule-builder practical dropdown options even when a catalog domain is unset.
    field_values: dict[str, list] = {}
    for p in decision.passes:
        for rule in p.table.rules:
            for c in rule.when:
                if c.value is None:
                    continue
                vals = c.value if isinstance(c.value, (list, tuple)) else [c.value]
                bucket = field_values.setdefault(c.field, [])
                for v in vals:
                    if v not in bucket:
                        bucket.append(v)
    return {
        "ruleset": ruleset,
        "decision": _jsonable(decision.to_dict()),
        # Phase 36a — the authored terse doc verbatim (stored source for a custom
        # ruleset, or the package authored source when seeding a built-in). This is the
        # shape the RuleBuilder edits; ``decision`` stays for the canonical view.
        "terse": _jsonable(edit_target),
        "is_custom": is_custom,
        "output_fields": decision.output_fields(),
        "referenced_fields": sorted(decision.referenced_fields()),
        "field_values": _jsonable(field_values),
    }


@router.delete("/scenarios/{name}", status_code=204)
async def delete_scenario_route(name: str, request: Request) -> Response:
    from bikescore_app.bna.scenarios import delete_scenario
    try:
        delete_scenario(_project_root(request), name)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


@router.post("/cities/{slug}/scenarios/apply", status_code=204)
async def apply_scenario_route(slug: str, body: ScenarioActionRequest, request: Request) -> Response:
    from bikescore_app.bna.scenarios import apply_scenario
    city_dir = _city_dir(request, slug)
    try:
        apply_scenario(_project_root(request), body.name, city_dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(status_code=204)


@router.post("/cities/{slug}/scenarios/save", status_code=204)
async def save_scenario_route(slug: str, body: ScenarioActionRequest, request: Request) -> Response:
    from bikescore_app.bna.scenarios import save_scenario
    city_dir = _city_dir(request, slug)
    save_scenario(_project_root(request), body.name, city_dir, complete=body.complete)
    return Response(status_code=204)


# ── Phase 34k — scenario-centric structured config + raw escape hatch ─────────
#
# Scenario editing is top-level (not city-scoped): the structured editors on the
# /scenarios page read/write the four editable domains directly against the named
# user scenario. Each read returns ``{declared, effective}`` — the sparse values the
# scenario itself declares, plus the resolved values the scenario produces when
# applied on top of the default foundation — so the UI can show inherited vs.
# overridden. Writes stay sparse: only the keys the editor sends are stored.

# Scalar config namespaces the structured editor may write (dict-of-field each).
_CONFIG_SCALAR_DOMAINS = ("scoring", "graph", "connectivity", "globals", "city")
# Domains surfaced in the GET response (read-only ones included).
_CONFIG_READ_DOMAINS = (*_CONFIG_SCALAR_DOMAINS, "variables", "intersection_attributes")
_LINK_STRESS_MODELS = {"max", "segment_only", "sum"}


class ScenarioConfigRequest(BaseModel):
    """Structured config payload — only declared domains are written (sparse)."""

    scoring: dict[str, Any] | None = None
    graph: dict[str, Any] | None = None
    connectivity: dict[str, Any] | None = None
    globals: dict[str, Any] | None = None
    city: dict[str, Any] | None = None
    variables: dict[str, Any] | None = None
    intersection_attributes: list[dict[str, Any]] | None = None


def _load_scenario_dict(project_root: Path, name: str) -> dict[str, Any]:
    """Parse a scenario's YAML into a dict (404 if missing)."""
    from bikescore_app.bna.scenarios import get_scenario

    text = get_scenario(project_root, name)
    if text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    content = yaml.safe_load(text) or {}
    if not isinstance(content, dict):
        raise HTTPException(status_code=422, detail="Scenario must be a YAML mapping.")
    return content


def _config_section(content: dict[str, Any]) -> dict[str, Any]:
    """Return the dict that holds config namespaces for this scenario.

    A ``type: complete`` scenario nests everything under ``config:``; a sparse
    scenario keeps namespaces at the top level (matching the attributes/destinations
    editors). Returns the mutable section in ``content`` to write into.
    """
    if isinstance(content.get("config"), dict):
        return content["config"]
    return content


def _scenario_layer(content: dict[str, Any]) -> dict[str, Any]:
    """Namespace-keyed layer for the resolver, unwrapping a complete scenario."""
    section = _config_section(content)
    return {
        k: v for k, v in section.items()
        if k not in ("type", "description", "version", "rule_sets")
    }


def _scenario_effective_config(project_root: Path, content: dict[str, Any], name: str):
    """Resolve the scenario on top of the default foundation → effective BNAConfig."""
    import bikescore.stages  # noqa: F401  ensure stages/registries are importable
    from bikescore.config import BNAConfig

    from bikescore_app.bna.config_resolver import _apply_layer

    config = BNAConfig.with_defaults()
    try:
        _apply_layer(config, _scenario_layer(content), {}, f"scenario:{name}", project_root)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cannot resolve scenario config: {exc}")
    return config


def _structured_config(config) -> dict[str, Any]:
    """Extract the editable config domains from an effective BNAConfig."""
    from bikescore_app.bna.config_resolver import _GLOBAL_FIELDS

    return {
        "scoring": {
            "people": config.scoring.people,
            "category_weights": dict(config.scoring.category_weights),
        },
        "graph": {
            "low_stress_threshold": config.graph.low_stress_threshold,
            "extra_thresholds": list(config.graph.extra_thresholds),
            "link_stress_model": config.graph.link_stress_model,
        },
        "connectivity": {
            "low_stress_ratio": config.connectivity.low_stress_ratio,
            "include_self_pairs": config.connectivity.include_self_pairs,
            "use_turn_restrictions": config.connectivity.use_turn_restrictions,
            "batches_per_worker": config.connectivity.batches_per_worker,
            "n_workers": config.connectivity.n_workers,
        },
        "globals": {f: getattr(config, f) for f in sorted(_GLOBAL_FIELDS)},
        "city": {
            "default_speed": config.city.default_speed,
            "state_default_speed": config.city.state_default_speed,
            "country": config.city.country,
        },
        "variables": dict(config.variables),
        # Each attribute carries a server-computed ``required`` flag sourced from core's
        # published STRESS_REQUIRED_ATTRIBUTES (index §8.2): the editor reads it rather
        # than re-declaring the mandated set client-side, so there is one source of truth.
        "intersection_attributes": [
            {**a.to_dict(), "required": a.name in STRESS_REQUIRED_ATTRIBUTES}
            for a in (config.intersection_attributes or [])
        ],
    }


@router.get("/scenarios/{name}/config")
async def get_scenario_config(name: str, request: Request) -> dict:
    """Structured config for the scenario: ``{declared, effective}``.

    ``declared`` is the sparse subset the scenario file itself sets (so the UI can
    mark overridden domains); ``effective`` is the resolved value each domain takes
    when the scenario is applied on the default foundation.
    """
    project_root = _project_root(request)
    content = _load_scenario_dict(project_root, name)
    layer = _scenario_layer(content)
    declared = {ns: layer[ns] for ns in _CONFIG_READ_DOMAINS if ns in layer}
    config = _scenario_effective_config(project_root, content, name)
    from bikescore.decision.analysis.variables import null_variables, undeclared_variables
    return {
        "declared": _jsonable(declared),
        "effective": _jsonable(_structured_config(config)),
        # Self-containment offer (Phase 35h): $var: referenced but not declared by this
        # scenario (the rules PUT path bypasses validate()). null_variables is advisory.
        "undeclared_variables": undeclared_variables(config),
        "null_variables": null_variables(config),
    }


@router.put("/scenarios/{name}/config", status_code=204)
async def put_scenario_config(
    name: str, body: ScenarioConfigRequest, request: Request
) -> Response:
    """Write the provided config domains into the scenario (sparse) after validation."""
    from bikescore_app.bna.scenarios import write_scenario

    project_root = _project_root(request)
    content = _load_scenario_dict(project_root, name)
    section = _config_section(content)

    # Merge only the provided keys; the scenario stays a sparse delta. Nested dicts
    # (category_weights, variables) are replaced wholesale with what the editor sends.
    for ns in _CONFIG_SCALAR_DOMAINS:
        provided = getattr(body, ns)
        if provided is not None:
            merged = dict(section.get(ns) or {})
            merged.update(provided)
            section[ns] = merged
    if body.variables is not None:
        section["variables"] = dict(body.variables)
    if body.intersection_attributes is not None:
        # Replace the whole list; the resolver keyed-merges entries by name onto the
        # four defaults, so sending the full effective set round-trips cleanly.
        section["intersection_attributes"] = [dict(a) for a in body.intersection_attributes]

    # Validate the resulting effective config (sum-to-100, unknown category,
    # threshold bounds, intersection-attribute completeness, link-stress model).
    config = _scenario_effective_config(project_root, content, name)
    try:
        config.validate()
    except ValueError as exc:  # ConfigValidationError subclasses ValueError
        raise HTTPException(status_code=400, detail=str(exc))
    if config.graph.link_stress_model not in _LINK_STRESS_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"graph.link_stress_model must be one of {sorted(_LINK_STRESS_MODELS)}, "
            f"got {config.graph.link_stress_model!r}",
        )

    try:
        write_scenario(project_root, name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)


# ── City config overrides (structured editors, Phase 34n) ────────────────────
#
# The city page reuses the same structured config editors as the scenario page,
# but writes into the city's scalar-only ``overrides`` layer in bikescore.yaml
# (locale facts + variables) rather than into a scenario file. The response shape
# matches the scenario config endpoint: ``{declared, effective}``.


@router.get("/cities/{slug}/city-config/config")
async def get_city_config_structured(slug: str, request: Request) -> dict:
    """Structured config for a city's override layer: ``{declared, effective}``.

    ``declared`` is the subset of override namespaces the city's bikescore.yaml sets
    (so the UI can mark overridden domains); ``effective`` is the city's resolved
    config (foundation ⊕ scenario stack ⊕ overrides).
    """
    import bikescore.stages  # noqa: F401  ensure stages/registries are importable

    from bikescore_app.bna.city_config import load_city_config
    from bikescore_app.bna.config_resolver import resolve_config

    city_dir = _city_dir(request, slug)
    cfg = load_city_config(city_dir)
    declared = {ns: cfg.overrides[ns] for ns in _CONFIG_READ_DOMAINS if ns in cfg.overrides}
    config, _ = resolve_config(city_dir)
    from bikescore.decision.analysis.variables import orphan_overrides
    override_vars = list((cfg.overrides.get("variables") or {}).keys())
    return {
        "declared": _jsonable(declared),
        "effective": _jsonable(_structured_config(config)),
        # Orphan city variable overrides (Phase 35h): set but referenced by no active
        # rule/attribute, so the override has no effect.
        "orphan_variables": orphan_overrides(config, override_vars),
    }


@router.put("/cities/{slug}/city-config/config", status_code=204)
async def put_city_config_structured(
    slug: str, body: ScenarioConfigRequest, request: Request
) -> Response:
    """Write the provided scalar config domains into the city's override layer.

    City overrides are scalar-only locale facts (``city.*``) and user-defined
    ``variables``; rulesets/destinations/intersection matchers belong to scenarios
    and are rejected by ``save_city_config``. Only the provided domains are merged
    (the override layer stays a sparse delta).
    """
    import bikescore.stages  # noqa: F401

    from bikescore_app.bna.city_config import CityConfigError, load_city_config, save_city_config
    from bikescore_app.bna.config_resolver import resolve_config

    city_dir = _city_dir(request, slug)
    cfg = load_city_config(city_dir)
    overrides = {ns: dict(entries) for ns, entries in cfg.overrides.items()}

    for ns in _CONFIG_SCALAR_DOMAINS:
        provided = getattr(body, ns)
        if provided is not None:
            merged = dict(overrides.get(ns) or {})
            merged.update(provided)
            overrides[ns] = merged
    if body.variables is not None:
        overrides["variables"] = dict(body.variables)

    cfg.overrides = overrides
    try:
        save_city_config(city_dir, cfg)  # enforces scalar-only override layer
    except CityConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Validate the resolved effective config (sum-to-100, unknown category, …).
    try:
        config, _ = resolve_config(city_dir)
        config.validate()
    except ValueError as exc:  # ConfigValidationError subclasses ValueError
        raise HTTPException(status_code=400, detail=str(exc))
    if config.graph.link_stress_model not in _LINK_STRESS_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"graph.link_stress_model must be one of {sorted(_LINK_STRESS_MODELS)}, "
            f"got {config.graph.link_stress_model!r}",
        )
    return Response(status_code=204)


@router.get("/scenarios/{name}/raw", response_model=ScenarioContent)
async def get_scenario_raw(name: str, request: Request) -> ScenarioContent:
    """Advanced escape hatch: the whole scenario as raw YAML text."""
    from bikescore_app.bna.scenarios import get_scenario

    text = get_scenario(_project_root(request), name)
    if text is None:
        raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
    return ScenarioContent(name=name, content=text)


@router.put("/scenarios/{name}/raw", status_code=204)
async def put_scenario_raw(name: str, body: ScenarioEditRequest, request: Request) -> Response:
    """Advanced escape hatch: overwrite the whole scenario from raw YAML text."""
    from bikescore_app.bna.scenarios import write_scenario

    content = _parse_yaml_dict(body.content)
    try:
        write_scenario(_project_root(request), name, content)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(status_code=204)
