"""Phase 30g editing surface — city-config scenario stack, the typed rule-builder
catalog, canonical decision read, inline DSL validation/analysis, and an
effective-config preview for the run launcher.

All logic reuses the same modules the CLI uses (``bikescore_app.bna.city_config``,
``bikescore_app.bna.config_resolver``, ``bikescore.decision``, ``bikescore.rules``); routes
hold no business logic. Catalog/validate/analyze are project-global (no city);
city-config / effective-preview are city-scoped.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from bikescore_app.bna.web.routes._helpers import _city_dir, _strip_rulesets

router = APIRouter()

# ruleset name (web vocabulary) -> default-ruleset loader, mirrors cli/rules.py.
_RULESETS: dict[str, tuple[str, str]] = {
    "stress_segment": ("stress", "default_segment_stress_rules"),
    "stress_intersection": ("stress", "default_intersection_stress_rules"),
}


def _jsonable(obj: Any) -> Any:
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


def _coerce_decision(data: dict):
    """Coerce a decision document into a canonical Decision.

    The rule-builder works in the canonical ``{name, passes}`` form (what
    ``/decision`` returns and what scenarios store); fall back to the terse
    authoring loader for hand-written ``{rules: [...]}`` input. Mirrors
    ``config_resolver._to_decision``.
    """
    from bikescore.decision import decision_from_doc

    return decision_from_doc(data)


# ── Request models ────────────────────────────────────────────────────────────

class CityConfigResponse(BaseModel):
    base: str | None = None  # the single scenario the city resolves from
    dataset: str | None
    overrides: dict[str, dict[str, Any]]


class SetCityScenarioRequest(BaseModel):
    scenario: str | None  # name of the single scenario (None clears it)


class DecisionBody(BaseModel):
    decision: dict[str, Any]
    output: str | None = None
    pass_name: str | None = None


class EffectiveConfigRequest(BaseModel):
    scenarios: list[str] | None = None
    set_overrides: dict[str, str] | None = None
    dataset: str | None = None


# ── City config: scenario stack ───────────────────────────────────────────────

@router.get("/cities/{slug}/city-config", response_model=CityConfigResponse)
async def get_city_config(slug: str, request: Request) -> CityConfigResponse:
    """Return the raw ``bikescore.yaml`` (scenario stack, dataset, scalar overrides)."""
    from bikescore_app.bna.city_config import load_city_config

    city_dir = _city_dir(request, slug)
    cfg = load_city_config(city_dir)
    return CityConfigResponse(
        base=cfg.base,
        dataset=cfg.dataset,
        overrides=cfg.overrides,
    )


@router.put("/cities/{slug}/city-config/scenario", status_code=204)
async def set_city_scenario(
    slug: str, body: SetCityScenarioRequest, request: Request
) -> Response:
    """Point the city at a single scenario (Phase 35j — a city resolves from one)."""
    from bikescore_app.bna.city_config import load_city_config, save_city_config
    from bikescore_app.bna.scenarios import get_scenario

    city_dir = _city_dir(request, slug)
    project_root = request.app.state.project_root
    if body.scenario is not None and get_scenario(project_root, body.scenario) is None:
        raise HTTPException(status_code=404, detail=f"Scenario {body.scenario!r} not found")
    cfg = load_city_config(city_dir)
    cfg.base = body.scenario
    save_city_config(city_dir, cfg)
    return Response(status_code=204)


# ── Effective-config preview (run launcher) ───────────────────────────────────

@router.post("/cities/{slug}/config/effective")
async def effective_config(
    slug: str, body: EffectiveConfigRequest, request: Request
) -> dict:
    """Resolve the effective config for a hypothetical run (city scenario, optionally
    replaced by a run-level scenario ⊕ scalar overrides ⊕ --set) and return display
    params + provenance."""
    import bikescore.stages  # noqa: F401  ensure stages registered

    from bikescore_app.bna.config_resolver import effective_namespace_params, resolve_config

    city_dir = _city_dir(request, slug)
    try:
        config, provenance = resolve_config(
            city_dir,
            run_scenarios=body.scenarios or None,
            run_set=body.set_overrides or None,
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    params = _strip_rulesets(effective_namespace_params(config)) or {}
    return {"params": _jsonable(params), "provenance": _jsonable(provenance)}


# ── DSL rule-builder: catalog ─────────────────────────────────────────────────

@router.get("/rules/catalog/{ruleset}")
async def rule_catalog(ruleset: str) -> dict:
    """Return the typed field catalog + op set for the rule-builder."""
    from bikescore.decision import OP_NAMES
    from bikescore.rules import catalog_for

    if ruleset not in _RULESETS:
        raise HTTPException(status_code=404, detail=f"Unknown ruleset {ruleset!r}")
    catalog = catalog_for(ruleset)
    fields = []
    if catalog is not None:
        for spec in catalog.fields.values():
            fields.append({
                "name": spec.name,
                "kind": spec.kind,
                "type": spec.type,
                "domain": list(spec.domain) if spec.domain else None,
                "provider": spec.provider,
            })
    return {
        "ruleset": ruleset,
        "fields": fields,
        "ops": sorted(OP_NAMES),
        "unary_ops": ["present", "absent", "is_null"],
        "list_ops": ["in", "not_in"],
    }


# ── DSL rule-builder: inline validation ───────────────────────────────────────

@router.post("/rules/{ruleset}/validate")
async def validate_rule_decision(ruleset: str, body: DecisionBody) -> dict:
    """Statically validate a posted decision (catalog-aware) — 30e checks."""
    from bikescore.rules import catalog_for

    from bikescore_app.bna.decision_analysis import find_unreachable, validate_decision

    if ruleset not in _RULESETS:
        raise HTTPException(status_code=404, detail=f"Unknown ruleset {ruleset!r}")
    try:
        decision = _coerce_decision(body.decision)
    except Exception as exc:
        return {"ok": False, "issues": [
            {"severity": "error", "code": "parse", "message": str(exc), "rule": None}
        ]}
    catalog = catalog_for(ruleset)
    issues = validate_decision(decision, catalog) + find_unreachable(decision)
    out = [
        {"severity": i.severity, "code": i.code, "message": i.message, "rule": i.rule_id}
        for i in issues
    ]
    return {"ok": not any(i["severity"] == "error" for i in out), "issues": out}


# ── DSL rule-builder: unique-context / shadow analysis ────────────────────────

@router.post("/rules/{ruleset}/analyze")
async def analyze_rule_decision(ruleset: str, body: DecisionBody) -> dict:
    """Unique decision contexts + shadowing/exhaustiveness over a posted decision."""
    from bikescore.rules import catalog_for

    from bikescore_app.bna.decision_analysis import (
        check_exhaustive,
        find_unreachable,
        unique_contexts,
    )

    if ruleset not in _RULESETS:
        raise HTTPException(status_code=404, detail=f"Unknown ruleset {ruleset!r}")
    try:
        decision = _coerce_decision(body.decision)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid decision: {exc}")
    catalog = catalog_for(ruleset)

    contexts: dict | None = None
    context_error: str | None = None
    try:
        ct = unique_contexts(
            decision, catalog,
            pass_name=body.pass_name,
            outputs=[body.output] if body.output else None,
        )
        contexts = {
            "fields": ct.fields,
            "outputs": ct.outputs,
            "n_cells": _jsonable(ct.n_cells),
            "n_contexts": len(ct.rows),
            "groups": _jsonable(ct.grouped()),
        }
    except ValueError as exc:
        context_error = str(exc)

    issues = find_unreachable(decision)
    try:
        issues += check_exhaustive(
            decision, catalog,
            pass_name=body.pass_name,
            outputs=[body.output] if body.output else None,
        )
    except ValueError:
        pass

    return {
        "contexts": contexts,
        "context_error": context_error,
        "issues": [
            {"severity": i.severity, "code": i.code, "message": i.message, "rule": i.rule_id}
            for i in issues
        ],
    }
