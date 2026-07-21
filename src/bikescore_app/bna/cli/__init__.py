"""bikescore CLI — main application entry point."""

from __future__ import annotations

import os
from pathlib import Path

import typer

from bikescore_app.bna.settings import load_settings

from . import (
    attributes,
    city,
    dataset,
    destinations,
    export,
    maintenance,
    osm,
    rules,
    run,
    scenario,
    settings,
    stage,
    validate,
)

app = typer.Typer(name="bikescore", help="bikescore — bicycle network analysis without PostGIS.")

app.add_typer(city.app,       name="city",        rich_help_panel="Basic")
app.add_typer(run.app,        name="run",         rich_help_panel="Basic")
app.add_typer(scenario.app,   name="scenario",    rich_help_panel="Basic")

app.add_typer(dataset.app,    name="dataset",     rich_help_panel="Advanced")
app.add_typer(export.app,     name="export",      rich_help_panel="Advanced")
app.add_typer(osm.app,        name="osm",         rich_help_panel="Advanced")
app.add_typer(rules.app,      name="rules",       rich_help_panel="Advanced")
app.add_typer(stage.app,      name="stage",       rich_help_panel="Advanced")
app.add_typer(validate.app,   name="validate",    rich_help_panel="Advanced")

app.add_typer(settings.app,   name="settings",    rich_help_panel="System")
maintenance.register_commands(app)

app.add_typer(attributes.app,    name="attributes",    rich_help_panel="Advanced")
app.add_typer(destinations.app,  name="destinations",  rich_help_panel="Advanced")


def resolve_project_root() -> Path:
    env = os.environ.get("BIKESCORE_PROJECT_ROOT")
    if env:
        return Path(env)
    return load_settings().project_root


def resolve_city_dir(city_slug: str | None) -> Path:
    """Return city directory given a slug, or infer from cwd via city.toml walk."""
    if city_slug is not None:
        city_dir = resolve_project_root() / city_slug
        if not city_dir.exists():
            raise typer.BadParameter(f"City not found: {city_slug!r}")
        return city_dir
    p = Path.cwd()
    while True:
        if (p / "city.toml").exists():
            return p
        if p.parent == p:
            raise typer.BadParameter(
                "Cannot infer city: no city.toml in current directory or parents. "
                "Pass --city <slug>."
            )
        p = p.parent


def main() -> None:
    app()


if __name__ == "__main__":
    main()
