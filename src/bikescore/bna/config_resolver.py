"""Workspace config resolver — the app half of the config layering (index §2 / B4).

``build_config`` (scenario doc -> ``BNAConfig``) and ``serialize_complete_config`` live
in the *core* library. This module adds everything that needs a **workspace**: the
per-city ``bikescore.yaml`` layering, run-level ``--scenario`` / ``--set`` overlays,
per-entry **provenance**, ``sparse_config_diff`` (for ``scenario save``), and the
scenario-library resolution (user scenarios over bundled ones).

The effective ``BNAConfig`` for a run is:

    scenario (self-contained structural source)
      ⊕ city overrides  (scalar-only locale facts)
      ⊕ --set           (per-run scalar one-offs)
      ⊕ destination filter (city include/exclude; can only shrink the active set)

The layer machinery here mirrors core's, but resolves catalog / scenario *names* against
the workspace — an orchestration concern the core deliberately refuses (it raises on a
catalog-by-name reference). ``serialize_complete_config`` is re-exported from core so the
"freeze a city to a complete scenario" path uses one implementation.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING, Any

from bikescore_bna.config_resolver import serialize_complete_config

from bikescore.bna.city_config import load_city_config

if TYPE_CHECKING:
    from bikescore_bna.config import BNAConfig

__all__ = [
    "ConfigResolverError",
    "effective_namespace_params",
    "effective_ruleset",
    "effective_stage_params",
    "resolve_config",
    "serialize_complete_config",
    "sparse_config_diff",
]


class ConfigResolverError(Exception):
    """Raised when a config layer references an unknown namespace or entry."""


# Config namespaces that map directly to a BNAConfig sub-config attribute.
_STAGE_NAMESPACES: frozenset[str] = frozenset({
    "city", "imputation", "stress", "graph",
    "connectivity", "scoring", "export", "cache",
})

# Top-level scalar BNAConfig fields, addressed under the ``globals`` namespace.
_GLOBAL_FIELDS: frozenset[str] = frozenset({
    "max_trip_distance", "block_road_buffer", "block_road_min_length",
    "output_srid", "min_path_length", "min_bbox_length",
})

# Ruleset-typed entries (value is a decision document → Decision), per namespace.
_RULESET_ENTRIES: dict[str, frozenset[str]] = {
    "stress": frozenset({"segment_rules", "intersection_rules"}),
}

# Structural namespaces block-replaced by a complete scenario (absence = removed).
_RULESET_FIELDS: tuple[tuple[str, str], ...] = (
    ("stress", "segment_rules"),
    ("stress", "intersection_rules"),
)

# Named rulesets → (config namespace, sub-config field).
_RULESET_LOCATIONS: dict[str, tuple[str, str]] = {
    "stress_segment": ("stress", "segment_rules"),
    "stress_intersection": ("stress", "intersection_rules"),
}

_RULESET_DEFAULT_LOADERS: dict[str, tuple[str, str]] = {
    "stress_segment": ("bikescore_bna.rules.stress_segment", "default_segment_stress_rules"),
    "stress_intersection": (
        "bikescore_bna.rules.stress_intersection", "default_intersection_stress_rules"),
}


# ── Public API ────────────────────────────────────────────────────────────────


def resolve_config(
    city_dir: Path,
    run_scenarios: list[str] | None = None,
    run_set: dict[str, Any] | None = None,
) -> tuple[BNAConfig, dict[str, str]]:
    """Resolve the effective ``BNAConfig`` for a run, plus per-entry provenance.

    A city resolves from a **single** scenario (``CityConfig.base``). There is no
    scenario stack (Phase 35j). A run-level ``--scenario`` *replaces* the city's
    scenario for that run.

    Args:
        city_dir: City directory containing ``bikescore.yaml`` (may be absent).
        run_scenarios: Run-level scenario override. When non-empty its last entry
            replaces the city's scenario for this run (no stacking).
        run_set: ``--set`` one-off scalar overrides ({dotted_key: value}).

    Returns:
        (effective config, provenance) where provenance maps each set entry to the
        layer that set it (``"scenario:<name>"``, ``"city"``, or ``"--set"``).
    """
    from bikescore_bna.config import BNAConfig

    city_dir = Path(city_dir)
    city_cfg = load_city_config(city_dir)
    project_root = city_dir.parent
    provenance: dict[str, str] = {}

    run_override = (run_scenarios or [None])[-1] if run_scenarios else None
    scenario_ref = run_override or city_cfg.base

    if scenario_ref is None:
        config = BNAConfig.with_defaults()
    else:
        config = _load_scenario(scenario_ref, project_root, provenance)

    _apply_layer(config, city_cfg.overrides, provenance, "city", project_root)
    _apply_set(config, run_set or {}, provenance)

    # Fill city/state default speeds from the city's FIPS (core owns the tables + lookup;
    # an explicit override/scenario value already set above wins). The shell only forwards
    # the CityIdentity — it holds no speed data of its own.
    if (city_dir / "city.toml").exists():
        from bikescore_bna.city import load_city
        from bikescore_bna.state_speeds import resolve_city_speed_defaults

        resolve_city_speed_defaults(config, load_city(city_dir))

    dest_filter = city_cfg.destinations
    if dest_filter is not None and config.destinations is not None:
        _apply_destination_filter(config.destinations, dest_filter)

    return config, provenance


def effective_stage_params(config: BNAConfig, stages: list[str]) -> dict[str, dict]:
    """Build the per-stage hashing snapshot ``{stage: config_slice_for_stage(...)}``."""
    from bikescore_bna.config import config_slice_for_stage

    return {stage: config_slice_for_stage(config, stage) for stage in stages}


def sparse_config_diff(config: BNAConfig) -> dict[str, Any]:
    """Return the sparse delta of ``config`` vs package defaults, as a scenario dict."""
    import yaml
    from bikescore_bna.config import BNAConfig
    from bikescore_bna.decision import Decision

    defaults = BNAConfig.with_defaults()
    out: dict[str, Any] = {}

    globals_delta: dict[str, Any] = {}
    for fld in sorted(_GLOBAL_FIELDS):
        if getattr(config, fld) != getattr(defaults, fld):
            globals_delta[fld] = getattr(config, fld)
    if globals_delta:
        out["globals"] = globals_delta

    for ns in sorted(_STAGE_NAMESPACES):
        sub = getattr(config, ns)
        dsub = getattr(defaults, ns)
        entry: dict[str, Any] = {}
        for fld in dataclasses.fields(sub):
            name = fld.name
            cur = getattr(sub, name)
            dflt = getattr(dsub, name)
            if isinstance(cur, Decision):
                if not isinstance(dflt, Decision) or cur.to_yaml() != dflt.to_yaml():
                    entry[name] = yaml.safe_load(cur.to_yaml())
            elif cur != dflt:
                if dataclasses.is_dataclass(cur) and not isinstance(cur, type):
                    entry[name] = dataclasses.asdict(cur)
                else:
                    entry[name] = cur
        if entry:
            out[ns] = entry

    if config.destinations is not None and defaults.destinations is not None:
        if config.destinations.to_dict() != defaults.destinations.to_dict():
            out["destinations"] = list(config.destinations.to_dict().values())

    if config.intersection_attributes is not None and defaults.intersection_attributes is not None:
        cur_attrs = [a.to_dict() for a in config.intersection_attributes]
        dflt_attrs = [a.to_dict() for a in defaults.intersection_attributes]
        if cur_attrs != dflt_attrs:
            out["intersection_attributes"] = cur_attrs

    variables_delta: dict = {}
    for k, v in config.variables.items():
        required = k in config.required_variables
        if defaults.variables.get(k) == v and not required:
            continue
        variables_delta[k] = _emit_variable(v, required)
    if variables_delta:
        out["variables"] = variables_delta

    return out


def effective_namespace_params(config: BNAConfig) -> dict[str, dict]:
    """Return the effective config as a namespace-keyed display dict."""
    from bikescore_bna.config import _serialize_config

    out: dict[str, dict] = {
        "globals": {f: getattr(config, f) for f in sorted(_GLOBAL_FIELDS)}
    }
    for ns in sorted(_STAGE_NAMESPACES):
        sub = getattr(config, ns)
        out[ns] = {
            fld.name: _serialize_config(getattr(sub, fld.name))
            for fld in dataclasses.fields(sub)
        }
    return out


def effective_ruleset(city_dir: Path, ruleset_name: str) -> tuple[Any, bool]:
    """Return (Decision, is_custom) for a named ruleset from the effective config."""
    from bikescore_bna.config import BNAConfig

    if ruleset_name not in _RULESET_LOCATIONS:
        raise KeyError(ruleset_name)
    ns, field = _RULESET_LOCATIONS[ruleset_name]
    config, _ = resolve_config(Path(city_dir))
    rs = getattr(getattr(config, ns), field)
    default_rs = getattr(getattr(BNAConfig.with_defaults(), ns), field)
    if rs is None:
        rs = _load_default_ruleset(ruleset_name)
    if default_rs is None:
        default_rs = _load_default_ruleset(ruleset_name)
    return rs, rs.to_yaml() != default_rs.to_yaml()


# ── Scenario loading ──────────────────────────────────────────────────────────


def _load_scenario(ref: str, project_root: Path, provenance: dict[str, str]) -> BNAConfig:
    """Load a city's single scenario into a ``BNAConfig`` (Phase 35j)."""
    import yaml as _yaml
    from bikescore_bna.config import BNAConfig

    from bikescore.bna.scenarios import ScenarioNotFoundError, get_scenario

    name, _, version_str = ref.partition("@")
    version = int(version_str) if version_str else None
    try:
        text = get_scenario(project_root, name, version=version)
    except ScenarioNotFoundError:
        raise ConfigResolverError(f"Scenario {ref!r} not found.")
    if text is None:
        raise ConfigResolverError(f"Scenario {ref!r} not found.")

    meta = _yaml.safe_load(text) or {}
    scenario_type = meta.get("type", "sparse")
    config = BNAConfig.with_defaults()

    if scenario_type == "complete":
        _clear_structural(config)
        config_section = meta.get("config", {}) or {}
        rule_sets_section = meta.get("rule_sets", {}) or {}
        _apply_layer(config, config_section, {}, f"scenario:{name}", project_root)
        _apply_rule_sets(config, rule_sets_section, ref)
    else:
        layer = {
            k: v for k, v in meta.items()
            if k not in ("description", "type", "version", "base")
        }
        _apply_layer(config, layer, provenance, f"scenario:{name}", project_root)

    return config


def _clear_structural(config: BNAConfig) -> None:
    """Empty the structural namespaces so a complete scenario block-replaces them."""
    from bikescore_bna.attributes import AttributeRegistry
    from bikescore_bna.destinations import DestinationRegistry

    config.attributes = AttributeRegistry()
    config.destinations = DestinationRegistry.from_dict({"destinations": []})
    config.intersection_attributes = []
    for ns, field_name in _RULESET_FIELDS:
        setattr(getattr(config, ns), field_name, None)


def _apply_rule_sets(config: BNAConfig, rule_sets_section: dict, ref: str) -> None:
    """Apply a complete scenario's ``rule_sets:`` block (each value → Decision)."""
    for ruleset_name, ruleset_val in rule_sets_section.items():
        location = _RULESET_LOCATIONS.get(ruleset_name)
        if location is None:
            raise ConfigResolverError(
                f"Unknown ruleset {ruleset_name!r} in complete scenario {ref!r}."
            )
        ns, field_name = location
        _set_entry(ns, getattr(config, ns), field_name, ruleset_val)


def _variable_declaration(val: Any) -> tuple[Any, bool | None]:
    """Normalize a ``variables:`` entry into ``(value, required)`` (Phase 36b)."""
    if (
        isinstance(val, dict)
        and ("default" in val or "required" in val)
        and set(val) <= {"default", "required"}
    ):
        return val.get("default"), val.get("required")
    return val, None


def _emit_variable(value: Any, required: bool) -> Any:
    """Serialize one variable to disk form: ``{default, required}`` when required."""
    if not required:
        return value
    decl: dict = {}
    if value is not None:
        decl["default"] = value
    decl["required"] = True
    return decl


# ── Structural merges ─────────────────────────────────────────────────────────


def _merge_destinations(registry: Any, entries: list) -> None:
    """Keyed-merge a list of destination entries into an existing registry."""
    from bikescore_bna.destinations import (
        _catalog_type_from_compact,
        _destination_type_from_dict,
    )

    def _is_full_form(d: dict) -> bool:
        return any(
            k in d for k in ("node_match", "area_match", "exclude_match", "way_match")
        )

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not name:
            continue
        enabled = entry.get("enabled")
        if enabled is False:
            if name in registry._types:
                registry.disable(name)
        elif set(entry.keys()) <= {"name", "enabled"}:
            if name in registry._types:
                registry.enable(name)
        else:
            new_type = (
                _destination_type_from_dict(entry)
                if _is_full_form(entry)
                else _catalog_type_from_compact(entry)
            )
            if name in registry._types:
                registry.replace(name, new_type)
            else:
                registry.register(new_type)


def _merge_intersection_attributes(attrs: list, entries: list) -> list:
    """Keyed-merge a list of compact intersection-attribute entries by ``name``."""
    from bikescore_bna.intersection_attributes import IntersectionAttribute

    by_name = {a.name: a for a in attrs}
    order = [a.name for a in attrs]
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not name:
            continue
        enabled = entry.get("enabled")
        if enabled is False:
            if name in by_name:
                by_name[name].enabled = False
            continue
        if set(entry.keys()) <= {"name", "enabled"}:
            if name in by_name:
                by_name[name].enabled = True
            continue
        new_attr = IntersectionAttribute.from_dict(entry)
        if name not in by_name:
            order.append(name)
        by_name[name] = new_attr
    return [by_name[n] for n in order]


def _apply_destination_filter(registry: Any, f: Any) -> None:
    """Apply a DestinationFilter to an existing registry in-place."""
    all_names = set(registry._types.keys())
    active_names = {t.name for t in registry.active()}

    if f.include is not None:
        unknown = set(f.include) - all_names
        if unknown:
            raise ConfigResolverError(
                f"destinations.include references unknown types: {sorted(unknown)}. "
                f"Valid types: {sorted(all_names)}"
            )
        for name in active_names - set(f.include):
            registry.disable(name)

    if f.exclude is not None:
        unknown = set(f.exclude) - all_names
        if unknown:
            raise ConfigResolverError(
                f"destinations.exclude references unknown types: {sorted(unknown)}. "
                f"Valid types: {sorted(all_names)}"
            )
        for name in f.exclude:
            if name in registry._types:
                registry.disable(name)


# ── Layer application ─────────────────────────────────────────────────────────


def _apply_layer(
    config: BNAConfig, layer: dict | None, provenance: dict[str, str], label: str,
    project_root: Path | None = None,
) -> None:
    for namespace, entries in (layer or {}).items():
        if namespace == "description":
            continue
        if namespace == "destinations":
            from bikescore_bna.destinations import DestinationRegistry

            if isinstance(entries, str):
                # Catalog-by-name is an orchestration feature (catalog library, 38k);
                # until it lands, a scenario must inline its destination list.
                raise ConfigResolverError(
                    f"Destination catalog reference by name ({entries!r}) is not yet "
                    "resolvable — inline the destination list in the scenario."
                )
            elif isinstance(entries, dict) and entries.get("replace") is True:
                types_raw = entries.get("types", [])
                config.destinations = DestinationRegistry.from_dict({"destinations": types_raw})
            elif isinstance(entries, list):
                if config.destinations is None:
                    config.destinations = DestinationRegistry.from_dict({"destinations": entries})
                else:
                    _merge_destinations(config.destinations, entries)
            else:
                config.destinations = DestinationRegistry.from_dict({"destinations": entries})
            provenance["destinations"] = label
            continue
        if namespace == "intersection_attributes":
            if not isinstance(entries, list):
                raise ConfigResolverError(
                    "'intersection_attributes' must be a list of {name, match} entries."
                )
            from bikescore_bna.intersection_attributes import default_intersection_attributes
            if config.intersection_attributes is None:
                config.intersection_attributes = default_intersection_attributes()
            config.intersection_attributes = _merge_intersection_attributes(
                config.intersection_attributes, entries
            )
            provenance["intersection_attributes"] = label
            continue
        if namespace == "attributes":
            if not isinstance(entries, list):
                raise ConfigResolverError("'attributes' must be a list of attribute definitions.")
            from bikescore_bna.attributes import AttributeRegistry, attribute_from_dict
            if config.attributes is None:
                config.attributes = AttributeRegistry()
            for raw_attribute in entries:
                feat = attribute_from_dict(raw_attribute)
                if feat.name in config.attributes._attributes:
                    config.attributes._attributes[feat.name] = feat
                else:
                    config.attributes.register(feat)
            provenance["attributes"] = label
            continue
        if namespace == "globals":
            for key, val in (entries or {}).items():
                _set_global(config, key, val)
                provenance[f"globals.{key}"] = label
            continue
        if namespace == "variables":
            if not isinstance(entries, dict):
                raise ConfigResolverError("'variables' must be a mapping of name: value.")
            for key, val in entries.items():
                value, required = _variable_declaration(val)
                config.variables[key] = value
                if required is True:
                    config.required_variables.add(key)
                elif required is False:
                    config.required_variables.discard(key)
                provenance[f"variables.{key}"] = label
            continue
        if namespace in _STAGE_NAMESPACES:
            sub = getattr(config, namespace)
            for key, val in (entries or {}).items():
                _set_entry(namespace, sub, key, val)
                provenance[f"{namespace}.{key}"] = label
            continue
        raise ConfigResolverError(
            f"Unknown config namespace '{namespace}' in layer '{label}'."
        )


def _apply_set(
    config: BNAConfig, run_set: dict[str, Any], provenance: dict[str, str]
) -> None:
    for raw_key, raw_val in run_set.items():
        val = _coerce(raw_val)
        if "." in raw_key:
            namespace, key = raw_key.split(".", 1)
        else:
            namespace, key = "globals", raw_key
        if namespace == "globals":
            _set_global(config, key, val)
        elif namespace == "variables":
            config.variables[key] = val
        elif namespace in _STAGE_NAMESPACES:
            _set_entry(namespace, getattr(config, namespace), key, val)
        else:
            raise ConfigResolverError(
                f"--set '{raw_key}': unknown config namespace '{namespace}'."
            )
        provenance[f"{namespace}.{key}"] = "--set"


def _to_decision(val: Any) -> Any:
    """Coerce a scenario/--set ruleset value into a Decision."""
    from bikescore_bna.decision import Decision, decision_from_doc

    if isinstance(val, Decision):
        return val
    return decision_from_doc(val)


def _set_entry(namespace: str, sub: Any, key: str, val: Any) -> None:
    if key in _RULESET_ENTRIES.get(namespace, frozenset()):
        val = _to_decision(val)
    if not hasattr(sub, key):
        raise ConfigResolverError(f"Unknown config entry '{namespace}.{key}'.")
    if isinstance(val, dict):
        existing = getattr(sub, key)
        if isinstance(existing, dict):
            val = {**existing, **val}
        elif dataclasses.is_dataclass(existing) and not isinstance(existing, type):
            val = type(existing)(**val)
    setattr(sub, key, val)


def _set_global(config: BNAConfig, key: str, val: Any) -> None:
    if key not in _GLOBAL_FIELDS:
        raise ConfigResolverError(f"Unknown global config field '{key}'.")
    setattr(config, key, val)


def _coerce(value: Any) -> Any:
    """Coerce a ``--set`` string into bool/int/float, leaving non-strings untouched."""
    if not isinstance(value, str):
        return value
    low = value.strip().lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _load_default_ruleset(ruleset_name: str) -> Any:
    import importlib

    module_name, loader_name = _RULESET_DEFAULT_LOADERS[ruleset_name]
    return getattr(importlib.import_module(module_name), loader_name)()
