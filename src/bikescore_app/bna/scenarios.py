"""Scenario library — the *management* half (index §2 / B4).

The core library ships read-only bundled-scenario discovery (``list_bundled_scenarios`` /
``get_bundled_scenario``). Saving, deriving, applying, and deleting *user* scenarios in a
workspace is an orchestration concern, and lives here. User scenarios live at
``project_root/scenarios/{name}.yaml``; bundled scenarios come from the core package.

A city resolves from **one** self-contained scenario (Phase 35j); there is no stack.
Customise by *deriving* a new scenario from a base (copy + edit). ``save_scenario``
freezes a city's effective config to a ``type:complete`` snapshot (or ``type:sparse``
delta); ``apply_scenario`` points the city at a scenario name.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from bikescore.scenarios import (
    ScenarioNotFoundError,
    get_bundled_scenario,
    list_bundled_scenarios,
)

GLOBAL_DEFAULT_SCENARIO = "default"

__all__ = [
    "GLOBAL_DEFAULT_SCENARIO",
    "ScenarioNotFoundError",
    "apply_scenario",
    "delete_scenario",
    "gc_scenarios",
    "get_scenario",
    "get_scenario_ruleset",
    "global_default_scenario",
    "list_scenarios",
    "load_scenario_dict",
    "save_scenario",
    "set_scenario_ruleset",
    "write_scenario",
]

#: ruleset name (CLI/web vocabulary) -> (config namespace, field) in a scenario dict.
_RULESET_LOCATIONS: dict[str, tuple[str, str]] = {
    "stress_segment": ("stress", "segment_rules"),
    "stress_intersection": ("stress", "intersection_rules"),
}


def _user_scenarios_dir(project_root: Path) -> Path:
    return Path(project_root) / "scenarios"


def global_default_scenario() -> str | None:
    """Return the name of the global default scenario, if it is bundled."""
    return GLOBAL_DEFAULT_SCENARIO if GLOBAL_DEFAULT_SCENARIO in list_bundled_scenarios() else None


def _scenario_type(content: dict) -> str:
    """Return the scenario type string; absent ``type:`` → 'sparse' (backward compat)."""
    return content.get("type", "sparse")


def list_scenarios(project_root: Path) -> list[dict]:
    """Return [{name, source, description, type, default}] for bundled + user scenarios."""
    results: list[dict] = []

    for name in list_bundled_scenarios():
        content = yaml.safe_load(get_bundled_scenario(name)) or {}
        results.append({
            "name": name,
            "source": "builtin",
            "description": content.get("description", ""),
            "type": _scenario_type(content),
            "default": name == GLOBAL_DEFAULT_SCENARIO,
        })

    user_dir = _user_scenarios_dir(project_root)
    if user_dir.exists():
        for f in sorted(user_dir.glob("*.yaml")):
            content = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            results.append({
                "name": f.stem,
                "source": "user",
                "description": content.get("description", ""),
                "type": _scenario_type(content),
                "default": False,
            })

    return results


def get_scenario(project_root: Path, name: str, version: int | None = None) -> str | None:
    """Return raw YAML text for a named scenario.

    User scenarios take precedence over bundled ones (no version support for user).
    When ``version`` is given, loads the versioned *bundled* scenario ``{name}@{version}``.
    Raises ScenarioNotFoundError if a versioned bundled file is requested but not found.
    """
    if version is None:
        user_path = _user_scenarios_dir(project_root) / f"{name}.yaml"
        if user_path.exists():
            return user_path.read_text(encoding="utf-8")
        try:
            return get_bundled_scenario(name)
        except ScenarioNotFoundError:
            return None
    else:
        try:
            return get_bundled_scenario(f"{name}@{version}")
        except ScenarioNotFoundError:
            raise ScenarioNotFoundError(
                f"Bundled scenario {name!r} version {version} not found."
            )


def load_scenario_dict(project_root: Path, name: str) -> dict[str, Any]:
    """Return the parsed config dict for a scenario (metadata keys dropped)."""
    text = get_scenario(project_root, name)
    if text is None:
        raise ValueError(f"Scenario {name!r} not found")
    content: dict[str, Any] = yaml.safe_load(text) or {}
    content.pop("description", None)
    content.pop("type", None)
    content.pop("version", None)
    return content


def save_scenario(
    project_root: Path,
    name: str,
    city_dir: Path,
    complete: bool = True,
) -> None:
    """Flatten a city's effective config to a user scenario.

    ``complete=True`` writes a ``type:complete`` frozen snapshot (every field explicit);
    ``complete=False`` writes a ``type:sparse`` delta vs package defaults.
    """
    from bikescore_app.bna.config_resolver import (
        resolve_config,
        serialize_complete_config,
        sparse_config_diff,
    )

    config, _ = resolve_config(Path(city_dir))

    scenarios_dir = _user_scenarios_dir(project_root)
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    out_path = scenarios_dir / f"{name}.yaml"

    if complete:
        body = serialize_complete_config(config)
        body["type"] = "complete"
    else:
        body = sparse_config_diff(config)
        body["type"] = "sparse"
    out_path.write_text(
        yaml.dump(body, default_flow_style=False, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def apply_scenario(project_root: Path, name: str, city_dir: Path) -> None:
    """Point the city at ``name`` as its single scenario (Phase 35j — no stack)."""
    if get_scenario(project_root, name) is None:
        raise ValueError(f"Scenario {name!r} not found")

    from bikescore_app.bna.city_config import load_city_config, save_city_config

    city_dir = Path(city_dir)
    config = load_city_config(city_dir)
    config.base = name
    save_city_config(city_dir, config)


def _bundled_names() -> set[str]:
    return set(list_bundled_scenarios())


def delete_scenario(project_root: Path, name: str) -> None:
    """Remove project_root/scenarios/{name}.yaml. Raise if name is a bundled scenario."""
    if name in _bundled_names():
        raise ValueError(f"Cannot delete bundled scenario {name!r}")

    path = _user_scenarios_dir(project_root) / f"{name}.yaml"
    if not path.exists():
        raise ValueError(f"Scenario {name!r} not found")
    path.unlink()


def gc_scenarios(project_root: Path, dry_run: bool = False) -> list[str]:
    """Remove user scenario version files (``name@N.yaml``) not pinned by any city.

    Bundled scenarios are package resources (read-only) and are never touched.
    Returns the list of (would-be) deleted file paths.
    """
    from bikescore_app.bna.city_config import load_city_config

    pinned_versions: set[tuple[str, int]] = set()
    cities_dir = Path(project_root)
    for city_yaml in cities_dir.glob("*/bikescore.yaml"):
        try:
            cfg = load_city_config(city_yaml.parent)
        except Exception:
            continue
        ref = cfg.base
        if ref and "@" in ref:
            n, _, v = ref.partition("@")
            try:
                pinned_versions.add((n, int(v)))
            except ValueError:
                pass

    user_dir = _user_scenarios_dir(project_root)
    deleted: list[str] = []
    if not user_dir.exists():
        return deleted
    for f in sorted(user_dir.glob("*.yaml")):
        stem = f.stem
        m = re.match(r"^(.+)@(\d+)$", stem)
        if not m:
            continue
        scenario_name, version = m.group(1), int(m.group(2))
        if (scenario_name, version) not in pinned_versions:
            deleted.append(str(f))
            if not dry_run:
                f.unlink()

    return deleted


def write_scenario(project_root: Path, name: str, content: dict[str, Any]) -> None:
    """Create or overwrite a *user* scenario. Raises on a bundled-name collision."""
    if not name or "/" in name or name.endswith(".yaml"):
        raise ValueError(f"Invalid scenario name {name!r}")
    if name in _bundled_names():
        raise ValueError(f"Cannot overwrite bundled scenario {name!r}")
    if not isinstance(content, dict):
        raise ValueError("Scenario content must be a mapping.")

    scenarios_dir = _user_scenarios_dir(project_root)
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    out_path = scenarios_dir / f"{name}.yaml"
    out_path.write_text(
        yaml.dump(content, default_flow_style=False, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def set_scenario_ruleset(
    project_root: Path, name: str, ruleset_name: str, decision: dict[str, Any]
) -> None:
    """Set one ruleset (canonical Decision dict) inside a user scenario."""
    if ruleset_name not in _RULESET_LOCATIONS:
        raise ValueError(f"Unknown ruleset {ruleset_name!r}")
    ns, field = _RULESET_LOCATIONS[ruleset_name]

    user_path = _user_scenarios_dir(project_root) / f"{name}.yaml"
    if user_path.exists():
        content = yaml.safe_load(user_path.read_text(encoding="utf-8")) or {}
        if not isinstance(content, dict):
            content = {}
    else:
        content = {}

    content.setdefault(ns, {})[field] = decision
    write_scenario(project_root, name, content)


def get_scenario_ruleset(
    project_root: Path, name: str, ruleset_name: str
) -> Any | None:
    """Return the decision value stored for one ruleset in a scenario, or None."""
    if ruleset_name not in _RULESET_LOCATIONS:
        raise ValueError(f"Unknown ruleset {ruleset_name!r}")
    ns, field = _RULESET_LOCATIONS[ruleset_name]
    text = get_scenario(project_root, name)
    if text is None:
        return None
    content = yaml.safe_load(text) or {}
    if not isinstance(content, dict):
        return None
    return (content.get(ns) or {}).get(field)
