"""bikescore destinations — list catalogs and effective destination types."""
from __future__ import annotations

import json

import typer

app = typer.Typer(help="Inspect destination catalogs and effective registry.")


@app.command("list-catalogs")
def list_catalogs_cmd(
    json_: bool = typer.Option(False, "--json", help="Output JSON"),
) -> None:
    """List all available destination catalogs."""
    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.scenarios import list_catalogs_detailed

    project_root = resolve_project_root()
    rows = list_catalogs_detailed(project_root, city_dir=None)

    if json_:
        typer.echo(json.dumps(rows, indent=2))
        return

    if not rows:
        typer.echo("(no catalogs found)")
        return

    col_widths = [
        max(len("NAME"), max(len(r["name"]) for r in rows)),
        max(len("SOURCE"), max(len(r["source"]) for r in rows)),
        max(len("TYPE_COUNT"), max(len(str(r["type_count"])) for r in rows)),
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
    typer.echo(fmt.format("NAME", "SOURCE", "TYPE_COUNT"))
    typer.echo(fmt.format(*("-" * w for w in col_widths)))
    for r in rows:
        typer.echo(fmt.format(r["name"], r["source"], str(r["type_count"])))


@app.command("list")
def list_destinations(
    city: str | None = typer.Option(None, help="City slug"),
    scenario: str | None = typer.Option(None, help="Scenario name"),
    json_: bool = typer.Option(False, "--json", help="Output JSON"),
) -> None:
    """List destination types effective for a city or declared in a scenario."""
    if city is not None and scenario is not None:
        raise typer.BadParameter("--city and --scenario are mutually exclusive")

    from bikescore_app.bna.cli import resolve_city_dir, resolve_project_root

    if scenario is not None:
        import yaml

        from bikescore_app.bna.scenarios import get_scenario

        project_root = resolve_project_root()
        text = get_scenario(project_root, scenario)
        if text is None:
            typer.echo(f"Scenario {scenario!r} not found.", err=True)
            raise typer.Exit(1)

        content = yaml.safe_load(text) or {}
        dests_raw = content.get("destinations")

        rows = []
        catalog_note = None

        if dests_raw is None:
            pass  # empty result
        elif isinstance(dests_raw, str):
            # String catalog ref — load that catalog
            from bikescore.destinations import DestinationRegistry
            catalog_note = dests_raw
            try:
                reg = DestinationRegistry.from_catalog(dests_raw, project_root)
                for t in reg._types.values():
                    rows.append({
                        "name": t.name,
                        "category": t.scoring_category,
                        "enabled": "yes" if t.enabled else "no",
                        "weight": str(t.category_weight) if t.category_weight is not None else "auto",
                    })
            except Exception as e:
                typer.echo(f"Warning: could not load catalog {dests_raw!r}: {e}", err=True)
        elif isinstance(dests_raw, list):
            from bikescore.destinations import DestinationRegistry
            try:
                reg = DestinationRegistry.from_dict(dests_raw)
                for t in reg._types.values():
                    rows.append({
                        "name": t.name,
                        "category": t.scoring_category,
                        "enabled": "yes" if t.enabled else "no",
                        "weight": str(t.category_weight) if t.category_weight is not None else "auto",
                    })
            except Exception:
                pass
        elif isinstance(dests_raw, dict):
            from bikescore.destinations import DestinationRegistry
            try:
                reg = DestinationRegistry.from_dict(dests_raw)
                for t in reg._types.values():
                    rows.append({
                        "name": t.name,
                        "category": t.scoring_category,
                        "enabled": "yes" if t.enabled else "no",
                        "weight": str(t.category_weight) if t.category_weight is not None else "auto",
                    })
            except Exception:
                pass

        if json_:
            out = rows
            if catalog_note:
                out = {"catalog": catalog_note, "types": rows}
            typer.echo(json.dumps(out, indent=2))
            return

        if catalog_note:
            typer.echo(f"(from catalog: {catalog_note})")

        if not rows:
            typer.echo("(no destinations)")
            return

        col_widths = [
            max(len("NAME"), max(len(r["name"]) for r in rows)),
            max(len("CATEGORY"), max(len(r["category"]) for r in rows)),
            max(len("ENABLED"), max(len(r["enabled"]) for r in rows)),
            max(len("WEIGHT"), max(len(r["weight"]) for r in rows)),
        ]
        fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
        typer.echo(fmt.format("NAME", "CATEGORY", "ENABLED", "WEIGHT"))
        typer.echo(fmt.format(*("-" * w for w in col_widths)))
        for r in rows:
            typer.echo(fmt.format(r["name"], r["category"], r["enabled"], r["weight"]))
        return

    # City mode (default)
    city_dir = resolve_city_dir(city)
    from bikescore.config import BNAConfig

    from bikescore_app.bna.config_resolver import resolve_config

    config, _ = resolve_config(city_dir)
    registry = config.destinations
    if registry is None:
        registry = BNAConfig.with_defaults().destinations

    rows = []
    for t in registry._types.values():
        source_catalog = getattr(registry, "_source_name", None) or "built-in"
        rows.append({
            "name": t.name,
            "category": t.scoring_category,
            "enabled": "yes" if t.enabled else "no",
            "weight": str(t.category_weight) if t.category_weight is not None else "auto",
            "source_catalog": source_catalog,
        })

    if json_:
        typer.echo(json.dumps(rows, indent=2))
        return

    if not rows:
        typer.echo("(no destinations)")
        return

    col_widths = [
        max(len("NAME"), max(len(r["name"]) for r in rows)),
        max(len("CATEGORY"), max(len(r["category"]) for r in rows)),
        max(len("ENABLED"), max(len(r["enabled"]) for r in rows)),
        max(len("WEIGHT"), max(len(r["weight"]) for r in rows)),
        max(len("SOURCE_CATALOG"), max(len(r["source_catalog"]) for r in rows)),
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
    typer.echo(fmt.format("NAME", "CATEGORY", "ENABLED", "WEIGHT", "SOURCE_CATALOG"))
    typer.echo(fmt.format(*("-" * w for w in col_widths)))
    for r in rows:
        typer.echo(fmt.format(r["name"], r["category"], r["enabled"], r["weight"], r["source_catalog"]))
