"""Manage global pipeline parameter scenarios."""

from __future__ import annotations

import json

import typer

app = typer.Typer(help="Manage global pipeline parameter scenarios.")


@app.command("list")
def scenario_list(as_json: bool = typer.Option(False, "--json")) -> None:
    """List bundled and user scenarios."""
    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.scenarios import list_scenarios

    entries = list_scenarios(resolve_project_root())
    if as_json:
        typer.echo(json.dumps(entries, indent=2))
        return

    if not entries:
        typer.echo("No scenarios found.")
        return
    for s in entries:
        type_tag = f"[{s.get('type', 'sparse')}]"
        src_tag = f"[{s['source']}]"
        typer.echo(f"{s['name']:<30} {src_tag:<10} {type_tag:<10}  {s['description'][:60]}")


@app.command("show")
def scenario_show(name: str = typer.Argument(..., help="Scenario name.")) -> None:
    """Show the raw YAML content of a scenario."""
    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.scenarios import get_scenario

    text = get_scenario(resolve_project_root(), name)
    if text is None:
        typer.echo(f"Scenario {name!r} not found. Run 'bikescore scenario list'.", err=True)
        raise typer.Exit(1)
    typer.echo(text, nl=False)


@app.command("apply")
def scenario_apply(
    name: str = typer.Argument(..., help="Scenario name."),
    city: str | None = typer.Option(None, "--city"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
) -> None:
    """Point the city at this scenario (Phase 35j — a city resolves from one scenario)."""
    from bikescore_app.bna.cli import resolve_city_dir, resolve_project_root
    from bikescore_app.bna.scenarios import apply_scenario, get_scenario

    project_root = resolve_project_root()
    if get_scenario(project_root, name) is None:
        typer.echo(f"Scenario {name!r} not found. Run 'bikescore scenario list'.", err=True)
        raise typer.Exit(1)

    city_dir = resolve_city_dir(city)
    apply_scenario(project_root, name, city_dir)
    typer.echo(f"City {city_dir} now resolves from scenario {name!r}")


@app.command("save")
def scenario_save(
    name: str = typer.Argument(..., help="Scenario name to write."),
    city: str | None = typer.Option(None, "--city"),
    complete: bool = typer.Option(
        True,
        "--complete/--sparse",
        help=(
            "Write a type:complete frozen snapshot of all config fields (default), "
            "or type:sparse delta vs package defaults."
        ),
    ),
) -> None:
    """Flatten city's effective config to a scenario (complete by default).

    --complete (default): writes a type:complete scenario with all config fields
    explicit — fully frozen, no dependency on package defaults. Suitable as a
    base: foundation. Use --sparse for a compact upgrade-friendly diff instead.
    """
    from bikescore_app.bna.cli import resolve_city_dir, resolve_project_root
    from bikescore_app.bna.scenarios import save_scenario

    city_dir = resolve_city_dir(city)
    save_scenario(resolve_project_root(), name, city_dir, complete=complete)
    kind = "complete" if complete else "sparse"
    typer.echo(f"Saved {kind} scenario {name!r}")


@app.command("delete")
def scenario_delete(name: str = typer.Argument(..., help="Scenario name.")) -> None:
    """Remove a user scenario."""
    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.scenarios import delete_scenario

    try:
        delete_scenario(resolve_project_root(), name)
    except ValueError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Deleted scenario {name!r}")


@app.command("gc")
def scenario_gc(
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be deleted without deleting."),
) -> None:
    """Remove versioned bundled scenario files (name@N.yaml) not pinned by any city.

    Scans all bikescore.yaml files for pinned base: references (e.g. default@3)
    and deletes bundled version files that are no longer referenced.
    """
    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.scenarios import gc_scenarios

    deleted = gc_scenarios(resolve_project_root(), dry_run=dry_run)
    if not deleted:
        typer.echo("Nothing to remove.")
        return
    label = "Would remove" if dry_run else "Removed"
    for p in deleted:
        typer.echo(f"{label}: {p}")


@app.command("validate")
def scenario_validate(name: str = typer.Argument(..., help="Scenario name.")) -> None:
    """Validate a scenario's effective config.

    Resolves the scenario (complete → self-contained; sparse → deltas over package
    defaults) and runs ``BNAConfig.validate()`` — producer/consumer column
    coupling (M6), scoring sum-to-100, intersection-attribute completeness, and
    threshold bounds. Reports the first failure; exits non-zero when invalid.
    """
    import bikescore.stages  # noqa: F401  ensure stages/registries are importable

    from bikescore_app.bna.cli import resolve_project_root
    from bikescore_app.bna.config_resolver import ConfigResolverError, _load_scenario
    from bikescore_app.bna.scenarios import get_scenario

    project_root = resolve_project_root()
    if get_scenario(project_root, name) is None:
        typer.echo(f"Scenario {name!r} not found. Run 'bikescore scenario list'.", err=True)
        raise typer.Exit(1)

    try:
        # Resolve exactly as a run would (complete → self-contained block-replace;
        # sparse → deltas over package defaults), then run BNAConfig.validate().
        config = _load_scenario(name, project_root, {})
        config.validate()
    except (ValueError, ConfigResolverError) as exc:  # ConfigValidationError ⊂ ValueError
        typer.echo(f"Scenario {name!r} is invalid: {exc}", err=True)
        raise typer.Exit(1)

    typer.echo(f"Scenario {name!r} is valid.")
