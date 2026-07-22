"""bikescore attributes — list effective attributes or scenario-scoped attributes."""
from __future__ import annotations

import json

import typer

app = typer.Typer(help="Inspect computed-column attributes.")


@app.command("list")
def list_attributes(
    city: str | None = typer.Option(None, help="City slug"),
    scenario: str | None = typer.Option(None, help="Scenario name (mutually exclusive with --city)"),
    json_: bool = typer.Option(False, "--json", help="Output JSON"),
) -> None:
    """List attributes effective for a city or declared in a scenario.

    Attributes no longer have stage gates (Phase 34i): they are all applied by the
    Attributes stage in a single topological order over their ``after:`` deps.
    """
    if city is not None and scenario is not None:
        raise typer.BadParameter("--city and --scenario are mutually exclusive")

    from bikescore_bna.attributes import load_builtin_attributes

    from bikescore.bna.cli import resolve_city_dir, resolve_project_root

    builtin_names = {f.name for f in load_builtin_attributes()}

    if scenario is not None:
        # Scenario mode — show attributes declared in the scenario YAML
        import yaml

        from bikescore.bna.scenarios import get_scenario

        project_root = resolve_project_root()
        text = get_scenario(project_root, scenario)
        if text is None:
            typer.echo(f"Scenario {scenario!r} not found.", err=True)
            raise typer.Exit(1)
        content = yaml.safe_load(text) or {}
        raw_attributes = content.get("attributes", [])

        from bikescore_bna.attributes import attribute_from_dict
        rows = []
        for d in (raw_attributes if isinstance(raw_attributes, list) else []):
            try:
                f = attribute_from_dict(d)
            except Exception:
                continue
            rows.append({
                "name": f.name,
                "after": ", ".join(f.after),
                "extra_tags": ", ".join(f.extra_tags),
            })

        if json_:
            typer.echo(json.dumps(rows, indent=2))
            return

        if not rows:
            typer.echo("(no attributes)")
            return

        col_widths = [
            max(len("NAME"), max(len(r["name"]) for r in rows)),
            max(len("AFTER"), max(len(r["after"]) for r in rows)),
            max(len("EXTRA_TAGS"), max(len(r["extra_tags"]) for r in rows)),
        ]
        fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
        typer.echo(fmt.format("NAME", "AFTER", "EXTRA_TAGS"))
        typer.echo(fmt.format(*("-" * w for w in col_widths)))
        for r in rows:
            typer.echo(fmt.format(r["name"], r["after"], r["extra_tags"]))
        return

    # City mode (default)
    city_dir = resolve_city_dir(city)
    from bikescore_bna.config import BNAConfig

    from bikescore.bna.config_resolver import resolve_config

    config, _ = resolve_config(city_dir)
    registry = config.attributes
    if registry is None:
        registry = BNAConfig.with_defaults().attributes

    rows = []
    for f in registry.in_topo_order():
        ftype = "built-in" if f.name in builtin_names else "custom"
        rows.append({
            "name": f.name,
            "type": ftype,
            "after": ", ".join(f.after),
            "extra_tags": ", ".join(f.extra_tags),
        })

    if json_:
        typer.echo(json.dumps(rows, indent=2))
        return

    if not rows:
        typer.echo("(no attributes)")
        return

    col_widths = [
        max(len("NAME"), max(len(r["name"]) for r in rows)),
        max(len("TYPE"), max(len(r["type"]) for r in rows)),
        max(len("AFTER"), max(len(r["after"]) for r in rows)),
        max(len("EXTRA_TAGS"), max(len(r["extra_tags"]) for r in rows)),
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
    typer.echo(fmt.format("NAME", "TYPE", "AFTER", "EXTRA_TAGS"))
    typer.echo(fmt.format(*("-" * w for w in col_widths)))
    for r in rows:
        typer.echo(fmt.format(r["name"], r["type"], r["after"], r["extra_tags"]))
