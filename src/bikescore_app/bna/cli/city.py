"""City management commands."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from bikescore.city import load_city

from . import config as config_module

app = typer.Typer(help="Manage cities.")
app.add_typer(config_module.app, name="config")


def _project_root() -> Path:
    from bikescore_app.bna.cli import resolve_project_root
    return resolve_project_root()


def _apply_preset(toml_text: str) -> dict:
    """Parse a bundled city preset TOML into identity field defaults."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]

    data = tomllib.loads(toml_text)
    city_data = data.get("city", {})
    return {
        "name": city_data.get("name"),
        "slug": city_data.get("slug"),
        "region": city_data.get("region"),
        "country": city_data.get("country"),
        "fips": city_data.get("fips"),
    }


@app.command("new")
def city_new(
    city_name: str | None = typer.Option(None, "--city", help="City name"),
    slug: str | None = typer.Option(None, "--slug", help="City slug"),
    region: str | None = typer.Option(None, "--region", help="State/region code"),
    country: str | None = typer.Option(None, "--country", help="Country code"),
    fips: str | None = typer.Option(None, "--fips", help="FIPS code"),
    preset: str | None = typer.Option(None, "--preset", help="Bundled city preset slug"),
    list_presets: bool = typer.Option(False, "--list-presets", help="List bundled city presets and exit"),
) -> None:
    """Scaffold a new city project directory."""
    if list_presets:
        from bikescore_app.bna.templates import list_templates

        for t in list_templates():
            region_str = f"  {t['region']}" if t.get("region") else ""
            typer.echo(f"{t['slug']:<40} {t['name']} ({t['country']}{region_str})")
        return

    preset_data: dict = {}
    if preset:
        from bikescore_app.bna.templates import get_template

        text = get_template(preset)
        if text is None:
            typer.echo(f"Unknown preset '{preset}'. Run 'bikescore city new --list-presets'.", err=True)
            raise typer.Exit(1)
        preset_data = _apply_preset(text)

    if city_name is None:
        city_name = preset_data.get("name") or typer.prompt("City name")
    if region is None:
        region = preset_data.get("region") or typer.prompt("Region/state code")
    city_name = city_name.strip().title()
    region = region.strip().title()
    if slug is None:
        slug = preset_data.get("slug")
        if slug is None:
            city_part = city_name.lower().replace(" ", "-")
            region_part = region.lower().replace(" ", "-")
            slug = f"{city_part}-{region_part}"
    if fips is None:
        fips = preset_data.get("fips")
    country = (country or preset_data.get("country") or "us").strip().title()

    root = _project_root()
    try:
        from bikescore_app.bna.city_init import scaffold_city
        city_dir = scaffold_city(root, city_name, slug, region, country, fips_code=fips)
    except FileExistsError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Created: {city_dir}")


@app.command("list")
def city_list(
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """List all cities under the project root."""
    root = _project_root()
    cities = []
    if root.exists():
        for d in sorted(root.iterdir()):
            if (d / "city.toml").exists():
                try:
                    c = load_city(d)
                    cities.append({"slug": c.slug, "name": c.name, "region": c.region, "country": c.country})
                except Exception:
                    cities.append({"slug": d.name, "name": "?", "region": "?", "country": "?"})

    if json_out:
        typer.echo(json.dumps(cities, default=str))
        return

    if not cities:
        typer.echo("No cities found.")
        return
    typer.echo(f"{'SLUG':<24} {'NAME':<32} {'REGION':<12} COUNTRY")
    typer.echo("-" * 76)
    for c in cities:
        typer.echo(f"{c['slug']:<24} {c['name']:<32} {c['region']:<12} {c['country']}")


@app.command("delete")
def city_delete(
    slug: str = typer.Argument(..., help="City slug to delete."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt."),
) -> None:
    """Delete a city directory recursively."""
    root = _project_root()
    city_dir = root / slug
    if not city_dir.exists():
        typer.echo(f"Error: city '{slug}' not found at {city_dir}", err=True)
        raise typer.Exit(1)
    if not yes:
        typer.confirm(f"Delete city '{slug}' at {city_dir}? This cannot be undone.", abort=True)
    from bikescore_app.bna.project import delete_city_project
    delete_city_project(slug, root)
    typer.echo(f"Deleted: {city_dir}")
