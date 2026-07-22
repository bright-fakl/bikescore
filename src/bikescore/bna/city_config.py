"""The per-city ``bikescore.yaml`` file — replaces the ``config/`` folder + ``inputs.yaml``.

A single per-city file holds three things (design-review §2.3):

```yaml
scenario: default                  # the ONE scenario this city resolves from
dataset: osm-2026                  # active dataset id; --dataset overrides per run
overrides:                         # SCALAR-ONLY locale facts (e.g. speed defaults)
  city:
    default_speed: 25
    state_default_speed: 55
```

A city points at **exactly one** scenario (Phase 35j / supplement M2-M3): there is no
scenario *stack*. To customise, derive a new scenario from a base and point the city at
it. The on-disk key is ``scenario:`` (read back through the ``CityConfig.base`` field, the
legacy key ``base:`` is still accepted for the same meaning).

`overrides` is a **scalar-only** layer: rulesets and destinations are *not* allowed
here — they live in scenarios (design-review §2.1/§2.3). The loader validates this.
`city.toml` stays pure identity (name/region/FIPS); there is no multi-file merge, no
``inputs.yaml``, no snapshots/deltas/modes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

CITY_CONFIG_FILENAME = "bikescore.yaml"

# Namespaces that must never appear under ``overrides`` (they are scenario-only).
_FORBIDDEN_OVERRIDE_NAMESPACES: frozenset[str] = frozenset({"destinations", "attributes"})

# Ruleset-typed entry keys that must never appear under ``overrides`` — rulesets are
# scenario-only. Keyed by the namespace they would live under.
_RULESET_ENTRY_KEYS: frozenset[str] = frozenset({
    "segment_rules", "intersection_rules",
})


class CityConfigError(Exception):
    """Raised when bikescore.yaml is structurally invalid or violates the scalar rule."""


@dataclass
class DestinationFilter:
    """City-level destination type filter applied after scenario resolution."""

    include: list[str] | None = None
    """When set, only these destination types remain active."""

    exclude: list[str] | None = None
    """These destination types are deactivated."""


@dataclass
class CityConfig:
    """Parsed contents of ``<city>/bikescore.yaml``."""

    base: str | None = None
    """The single scenario this city resolves from (Phase 35j / supplement M2).
    A ``type:complete`` scenario is read as the self-contained structural source;
    a sparse scenario is read as deltas over package defaults. When absent the
    resolver uses ``BNAConfig.with_defaults()``. Supports a pinned version
    (``default@3``). Serialized as ``scenario:`` (legacy ``base:`` still read).
    """

    dataset: str | None = None
    """Active dataset id. Overridden per-run by ``--dataset``."""

    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Scalar-only city override layer: ``{namespace: {entry: scalar_value}}``."""

    destinations: DestinationFilter | None = None
    """City-level destination filter — applied after the scenario resolves."""


def _is_scalar(value: Any) -> bool:
    if value is None or isinstance(value, (bool, int, float, str)):
        return True
    if isinstance(value, list):
        return all(_is_scalar(v) for v in value)
    return False


def validate_overrides(overrides: dict) -> None:
    """Raise CityConfigError if overrides contains rulesets, destinations, or non-scalars."""
    if not isinstance(overrides, dict):
        raise CityConfigError("'overrides' must be a mapping of namespace -> {key: value}.")
    for namespace, entries in overrides.items():
        if namespace in _FORBIDDEN_OVERRIDE_NAMESPACES:
            raise CityConfigError(
                f"'{namespace}' is not allowed under overrides — it belongs in a "
                "scenario. City overrides are scalar locale facts only."
            )
        if not isinstance(entries, dict):
            raise CityConfigError(
                f"overrides.{namespace} must be a mapping of key -> scalar value."
            )
        for key, value in entries.items():
            if key in _RULESET_ENTRY_KEYS:
                raise CityConfigError(
                    f"'{namespace}.{key}' is a ruleset and is not allowed under "
                    "overrides — rulesets belong in a scenario."
                )
            if not _is_scalar(value):
                raise CityConfigError(
                    f"overrides.{namespace}.{key} must be a scalar (or list of "
                    f"scalars); got {type(value).__name__}. Rulesets/destinations "
                    "belong in scenarios."
                )


def city_config_path(city_dir: Path) -> Path:
    return Path(city_dir) / CITY_CONFIG_FILENAME


def load_city_config(city_dir: Path) -> CityConfig:
    """Parse ``<city_dir>/bikescore.yaml``. Returns an empty CityConfig if missing.

    Raises CityConfigError on a malformed file or an illegal (non-scalar) override.
    """
    path = city_config_path(city_dir)
    if not path.exists():
        return CityConfig()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise CityConfigError(f"{path} must contain a YAML mapping at the top level.")

    dataset = raw.get("dataset")
    if dataset is not None and not isinstance(dataset, str):
        raise CityConfigError("'dataset' must be a string.")

    base = raw.get("scenario", raw.get("base"))
    if base is not None and not isinstance(base, str):
        raise CityConfigError(
            "'scenario' must be a string (scenario name, optionally @version)."
        )

    overrides = raw.get("overrides", {}) or {}
    validate_overrides(overrides)

    dest_raw = raw.get("destinations")
    dest_filter = None
    if dest_raw is not None:
        if not isinstance(dest_raw, dict):
            raise CityConfigError("'destinations' at top level must be a mapping.")
        include = dest_raw.get("include")
        exclude = dest_raw.get("exclude")
        dest_filter = DestinationFilter(include=include, exclude=exclude)

    return CityConfig(
        base=base,
        dataset=dataset,
        overrides=overrides,
        destinations=dest_filter,
    )


def save_city_config(city_dir: Path, config: CityConfig) -> None:
    """Write ``bikescore.yaml`` atomically. Validates overrides before writing."""
    validate_overrides(config.overrides)
    data: dict[str, Any] = {}
    if config.base is not None:
        data["scenario"] = config.base
    if config.dataset is not None:
        data["dataset"] = config.dataset
    if config.overrides:
        data["overrides"] = config.overrides
    if config.destinations is not None:
        dest_data: dict[str, Any] = {}
        if config.destinations.include is not None:
            dest_data["include"] = list(config.destinations.include)
        if config.destinations.exclude is not None:
            dest_data["exclude"] = list(config.destinations.exclude)
        if dest_data:
            data["destinations"] = dest_data

    path = city_config_path(city_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(
        yaml.dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    os.replace(tmp, path)


def set_active_dataset(city_dir: Path, dataset_id: str) -> None:
    """Set the active dataset id in bikescore.yaml (creates the file if missing)."""
    config = load_city_config(city_dir)
    config.dataset = dataset_id
    save_city_config(city_dir, config)


def load_active_dataset_id(city_dir: Path) -> str | None:
    """Return the active dataset id from bikescore.yaml, or None."""
    return load_city_config(city_dir).dataset
