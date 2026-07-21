"""Stage inspection commands."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import typer

app = typer.Typer(help="Inspect computed stage metadata.")


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


def _svc(city_dir: Path):
    from bikescore_app.bna.services.stage_service import StageService
    return StageService(city_dir)


def _json_out(obj: list) -> None:
    def _default(o):
        if dataclasses.is_dataclass(o):
            return dataclasses.asdict(o)
        from datetime import datetime
        if isinstance(o, datetime):
            return o.isoformat()
        return str(o)
    typer.echo(json.dumps([dataclasses.asdict(r) if dataclasses.is_dataclass(r) else r for r in obj], default=_default))


@app.command("list")
def stage_list(
    run: str | None = typer.Option(None, "--run", help="Filter by run ID."),
    name: str | None = typer.Option(None, "--name", help="Filter by stage name."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List computed stages."""
    city_dir = _resolve(city)
    stages = _svc(city_dir).list_stages(run_id=run, stage_name=name)
    if json_out:
        _json_out(stages)
        return
    if not stages:
        typer.echo("No stages.")
        return
    typer.echo(f"{'STAGE':<20} {'HASH':<14} {'VERSION':<12} COMPUTED-AT")
    typer.echo("-" * 70)
    for s in stages:
        typer.echo(f"{s.stage_name:<20} {s.stage_hash[:12]:<14} {s.stage_version:<12} {s.computed_at}")


@app.command("show")
def stage_show(
    hash_: str = typer.Argument(..., metavar="HASH"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show details of a computed stage."""
    from bikescore_app.bna.services.stage_service import StageNotFoundError
    city_dir = _resolve(city)
    try:
        s = _svc(city_dir).get_stage(hash_)
    except StageNotFoundError:
        typer.echo(f"Stage not found: {hash_}", err=True)
        raise typer.Exit(1)
    typer.echo(f"stage_name:    {s.stage_name}")
    typer.echo(f"stage_hash:    {s.stage_hash}")
    typer.echo(f"stage_version: {s.stage_version}")
    typer.echo(f"computed_at:   {s.computed_at}")
    typer.echo(f"exec_ms:       {s.execution_time_ms}")
    typer.echo(f"output_dir:    {s.output_directory}")
    typer.echo(f"input_hashes:  {s.input_hashes}")
    typer.echo(f"params:        {json.dumps(s.param_snapshot, indent=2)}")


@app.command("versions")
def stage_versions(
    stage_name: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """List all computed versions of a stage, newest first."""
    city_dir = _resolve(city)
    versions = _svc(city_dir).list_versions(stage_name)
    if not versions:
        typer.echo(f"No versions of '{stage_name}'.")
        return
    for v in versions:
        typer.echo(f"{v.stage_hash[:12]}  v{v.stage_version}  {v.computed_at}")


@app.command("upstream")
def stage_upstream(
    hash_: str = typer.Argument(..., metavar="HASH"),
    full: bool = typer.Option(False, "--full", help="Recursive upstream."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show upstream (input) stages."""
    from bikescore_app.bna.services.stage_service import StageNotFoundError
    city_dir = _resolve(city)
    try:
        ups = _svc(city_dir).get_upstream(hash_, full=full)
    except StageNotFoundError:
        typer.echo(f"Stage not found: {hash_}", err=True)
        raise typer.Exit(1)
    if not ups:
        typer.echo("No upstream stages.")
        return
    for u in ups:
        typer.echo(f"{u.stage_hash[:12]}  {u.stage_name}  {u.computed_at}")


@app.command("downstream")
def stage_downstream(
    hash_: str = typer.Argument(..., metavar="HASH"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show downstream (dependent) stages."""
    from bikescore_app.bna.services.stage_service import StageNotFoundError
    city_dir = _resolve(city)
    try:
        dns = _svc(city_dir).get_downstream(hash_)
    except StageNotFoundError:
        typer.echo(f"Stage not found: {hash_}", err=True)
        raise typer.Exit(1)
    if not dns:
        typer.echo("No downstream stages.")
        return
    for d in dns:
        typer.echo(f"{d.stage_hash[:12]}  {d.stage_name}  {d.computed_at}")


@app.command("runs")
def stage_runs(
    hash_: str = typer.Argument(..., metavar="HASH"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """List runs that reference a stage."""
    city_dir = _resolve(city)
    runs = _svc(city_dir).get_stage_runs(hash_)
    if not runs:
        typer.echo("No runs reference this stage.")
        return
    for r in runs:
        typer.echo(f"{r.run_id}  {r.status}  {r.created_at}")
