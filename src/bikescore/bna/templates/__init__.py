"""Bundled city template loader."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

# Maps API ruleset name → library data filename (without .yaml extension)
_RULESET_SOURCE_MAP = {
    "stress_segment": "segment_stress",
    "stress_intersection": "intersection_stress",
}


def copy_default_rules(rules_dir: Path) -> None:
    """Copy bundled rule YAML defaults into a city's rules/ directory (skip existing)."""
    rules_dir.mkdir(parents=True, exist_ok=True)
    rules_pkg = files("bikescore_bna") / "rules" / "data"
    for api_name, src_name in _RULESET_SOURCE_MAP.items():
        src = rules_pkg / f"{src_name}.yaml"
        dst = rules_dir / f"{api_name}.yaml"
        if not dst.exists():
            try:
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                pass


def get_default_ruleset_text(api_name: str) -> str | None:
    """Return the raw YAML text of the bundled default for a given API ruleset name."""
    src_name = _RULESET_SOURCE_MAP.get(api_name)
    if src_name is None:
        return None
    try:
        rules_pkg = files("bikescore_bna") / "rules" / "data"
        return (rules_pkg / f"{src_name}.yaml").read_text(encoding="utf-8")
    except Exception:
        return None


def list_templates() -> list[dict]:
    """Return [{slug, name, country, region}] for all bundled city templates."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]

    results = []
    cities_pkg = files("bikescore.bna.templates") / "cities"
    for f in sorted(cities_pkg.iterdir()):
        if f.name.endswith(".toml"):
            data = tomllib.loads(f.read_text(encoding="utf-8"))
            city = data.get("city", {})
            results.append({
                "slug": f.name.removesuffix(".toml"),
                "name": city.get("name", ""),
                "country": city.get("country", ""),
                "region": city.get("region"),
            })
    return results


def get_template(slug: str) -> str | None:
    """Return raw TOML text for a named template, or None if not found."""
    cities_pkg = files("bikescore.bna.templates") / "cities"
    path = cities_pkg / f"{slug}.toml"
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
