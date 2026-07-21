"""Run management commands."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import typer

app = typer.Typer(help="Manage pipeline runs.")


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


def _svc(city_dir: Path):
    from bikescore_app.bna.services.run_service import RunService
    return RunService(city_dir)


def _fmt_dt(dt) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M") if hasattr(dt, "strftime") else str(dt)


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
def run_list(
    dataset: str | None = typer.Option(None, "--dataset", help="Filter by dataset ID."),
    status: str | None = typer.Option(None, "--status", help="Filter by status."),
    tag: str | None = typer.Option(None, "--tag", help="Filter by tag."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List pipeline runs."""
    city_dir = _resolve(city)
    runs = _svc(city_dir).list_runs(status=status, tag=tag, dataset_id=dataset)
    if json_out:
        _json_out(runs)
        return
    if not runs:
        typer.echo("No runs.")
        return
    typer.echo(f"{'RUN ID':<28} {'STATUS':<12} {'NAME':<24} CREATED")
    typer.echo("-" * 78)
    for r in runs:
        typer.echo(f"{r.run_id:<28} {r.status:<12} {(r.name or ''):<24} {_fmt_dt(r.created_at)}")


@app.command("show")
def run_show(
    run_id: str = typer.Argument(...),
    stages: bool = typer.Option(False, "--stages", help="Show stage table."),
    diff: bool = typer.Option(False, "--diff", help="Show workspace delta."),
    downstream: bool = typer.Option(False, "--downstream", help="Show downstream runs."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show run details."""
    from bikescore_app.bna.services.run_service import RunNotFoundError
    city_dir = _resolve(city)
    svc = _svc(city_dir)
    try:
        run = svc.get_run(run_id)
    except RunNotFoundError:
        typer.echo(f"Run not found: {run_id}", err=True)
        raise typer.Exit(1)

    typer.echo(f"run_id:     {run.run_id}")
    typer.echo(f"city_slug:  {run.city_slug}")
    typer.echo(f"status:     {run.status}")
    typer.echo(f"name:       {run.name or '—'}")
    typer.echo(f"created_at: {_fmt_dt(run.created_at)}")
    typer.echo(f"completed:  {_fmt_dt(run.completed_at)}")
    if run.error_message:
        typer.echo(f"error:      {run.error_message}")
    typer.echo(f"protected:  {run.protected}")
    typer.echo(f"tags:       {run.tags}")

    if stages:
        stage_rows = svc.get_run_stages(run_id)
        typer.echo(f"\n{'STAGE':<20} {'HASH':<16} COMPUTED-HERE")
        typer.echo("-" * 50)
        for s in stage_rows:
            here = "yes" if s.computed_here else "reused"
            typer.echo(f"{s.stage_name:<20} {s.stage_hash[:12]:<16} {here}")

    if diff:
        snapshot = run.config_snapshot or {}
        typer.echo("\n=== Effective config (recorded) ===")
        typer.echo(f"scenarios: {snapshot.get('scenarios', [])}")
        typer.echo(f"set:       {snapshot.get('set', {})}")
        typer.echo(f"dataset:   {snapshot.get('dataset')}")

    if downstream:
        deps = svc.get_dependents(run_id)
        typer.echo(f"\nDownstream runs ({len(deps)}):")
        for d in deps:
            typer.echo(f"  {d.run_id}  {d.status}")


@app.command("plan")
def run_plan(
    from_: str | None = typer.Option(None, "--from", help="Start from stage."),
    to: str | None = typer.Option(None, "--to", help="Stop after stage."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show what would be computed vs reused (content-addressed) without running."""
    from bikescore_app.engine.planner import UpstreamNotCachedError

    city_dir = _resolve(city)
    try:
        plans = _svc(city_dir).plan_run(from_stage=from_, until_stage=to)
    except UpstreamNotCachedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)

    typer.echo(f"{'STAGE':<20} {'ACTION':<10} REASON")
    typer.echo("-" * 70)
    for plan in plans:
        typer.echo(f"{plan.stage_name:<20} {plan.action:<10} {plan.reason}")


@app.command("new")
def run_new(
    like: str | None = typer.Option(
        None, "--like",
        help="Seed this run's scenarios/--set/dataset from an existing run (launch-time copy; no stored link).",
    ),
    name: str | None = typer.Option(None, "--name", help="Human-readable label."),
    tag: list[str] | None = typer.Option(None, "--tag"),
    from_: str | None = typer.Option(None, "--from", help="Start from stage."),
    to: str | None = typer.Option(None, "--to", help="Stop after stage."),
    scenario: list[str] | None = typer.Option(None, "--scenario", help="Append scenario(s) for this run."),
    set_: list[str] | None = typer.Option(None, "--set", help="One-off scalar override (key=value)."),
    dataset: str | None = typer.Option(None, "--dataset", help="Override the active dataset for this run."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Execute the pipeline and record a new run.

    Reuse is content-addressed: cached stages are reused automatically with no
    base run. Use --like to copy another run's scenario/--set/dataset selection.
    """
    from bikescore.config import ConfigValidationError

    from bikescore_app.engine.engine import (
        DuplicateRunNameError,
        MissingDatasetInputError,
        NoStagesComputeError,
        RunExecutionError,
    )
    from bikescore_app.engine.planner import UpstreamNotCachedError

    city_dir = _resolve(city)

    from bikescore.city import load_city
    city_identity = load_city(city_dir)

    set_overrides: dict[str, str] = {}
    scenarios: list[str] = []
    dataset_sel: str | None = dataset

    # ── --like: launch-time copy of a prior run's effective selection ─────────
    if like is not None:
        from bikescore_app.bna.services.run_service import RunNotFoundError
        try:
            seed = _svc(city_dir).get_run(like)
        except RunNotFoundError:
            typer.echo(f"Run not found: {like}", err=True)
            raise typer.Exit(1)
        snap = seed.config_snapshot or {}
        scenarios = list(snap.get("scenarios", []) or [])
        for k, v in (snap.get("set", {}) or {}).items():
            set_overrides[str(k)] = str(v)
        if dataset_sel is None:
            dataset_sel = snap.get("dataset")

    # CLI --scenario appends after the --like seed; --set overrides it.
    scenarios += list(scenario or [])
    for item in (set_ or []):
        if "=" not in item:
            typer.echo(f"Invalid --set '{item}', expected key=value.", err=True)
            raise typer.Exit(1)
        k, v = item.split("=", 1)
        set_overrides[k.strip()] = v.strip()

    svc = _svc(city_dir)

    def _on_start(stage_name: str) -> None:
        typer.echo(f"  → {stage_name} …")

    def _on_complete(stage_name: str, meta: dict) -> None:
        typer.echo(f"  ✓ {stage_name}")

    typer.echo(f"Starting run for city '{city_identity.slug}' …")
    try:
        # RunService.run is the app's run-prep chokepoint: it resolves the effective
        # config (scenarios + --set), gates it via validate(runtime=True), resolves the
        # active dataset, then drives the domain-free engine (which content-addresses and
        # reuses cached stages). No base run — reuse is automatic.
        run_id = svc.run(
            run_name=name,
            from_stage=from_,
            to_stage=to,
            tags=tag or [],
            scenarios=scenarios or None,
            set_overrides=set_overrides or None,
            dataset=dataset_sel,
            on_stage_start=_on_start,
            on_stage_complete=_on_complete,
        ).run_id
    except ConfigValidationError as exc:
        typer.echo(f"Invalid config: {exc}", err=True)
        raise typer.Exit(1)
    except NoStagesComputeError as exc:
        typer.echo(f"Nothing to do: {exc}", err=True)
        raise typer.Exit(0)
    except DuplicateRunNameError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)
    except (MissingDatasetInputError, UpstreamNotCachedError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)
    except RunExecutionError as exc:
        typer.echo(f"Run {exc.run_id} failed: {exc}  (see {exc.log_path})", err=True)
        raise typer.Exit(1)
    typer.echo(f"Run complete: {run_id}")


@app.command("resume")
def run_resume(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Resume a failed/incomplete run.

    Content-addressed reuse makes resume a re-run of the original run's recorded
    selection (scenarios / --set / dataset): every stage that already completed is
    reused by content hash, so only the incomplete tail recomputes. This records a
    fresh run_id rather than mutating the failed one.
    """
    from bikescore_app.bna.services.run_service import RunNotFoundError

    city_dir = _resolve(city)
    svc = _svc(city_dir)
    try:
        seed = svc.get_run(run_id)
    except RunNotFoundError:
        typer.echo(f"Run not found: {run_id}", err=True)
        raise typer.Exit(1)

    snap = seed.config_snapshot or {}
    scenarios = list(snap.get("scenarios", []) or [])
    set_overrides = {str(k): str(v) for k, v in (snap.get("set", {}) or {}).items()}
    typer.echo(f"Resuming from {run_id} (cached stages reused) …")
    new_id = svc.run(
        scenarios=scenarios or None,
        set_overrides=set_overrides or None,
        dataset=snap.get("dataset"),
        on_stage_start=lambda s: typer.echo(f"  → {s} …"),
        on_stage_complete=lambda s, _m: typer.echo(f"  ✓ {s}"),
    ).run_id
    typer.echo(f"Resumed as: {new_id}")


@app.command("stop")
def run_stop(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Stop a running run (marks as failed)."""
    from bikescore_app.bna.services.run_service import RunNotActiveError
    city_dir = _resolve(city)
    try:
        _svc(city_dir).stop_run(run_id)
        typer.echo(f"Stopped: {run_id}")
    except RunNotActiveError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)


@app.command("status")
def run_status(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show the current status of a run."""
    from bikescore_app.bna.services.run_service import RunNotFoundError
    city_dir = _resolve(city)
    try:
        run = _svc(city_dir).get_run(run_id)
    except RunNotFoundError:
        typer.echo(f"Run not found: {run_id}", err=True)
        raise typer.Exit(1)
    typer.echo(f"{run.run_id}  status={run.status}  created={_fmt_dt(run.created_at)}")


@app.command("logs")
def run_logs(
    run_id: str = typer.Argument(...),
    stage: str | None = typer.Option(None, "--stage", help="Filter to a specific stage."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show logs for a run (reads log files from outputs/)."""
    from bikescore_app.bna.services.run_service import RunNotFoundError
    city_dir = _resolve(city)
    try:
        _svc(city_dir).get_run(run_id)
    except RunNotFoundError:
        typer.echo(f"Run not found: {run_id}", err=True)
        raise typer.Exit(1)

    logs_dir = city_dir / "outputs" / "logs"
    if not logs_dir.exists():
        typer.echo("No log files found.")
        return

    pattern = f"*{run_id}*" if not stage else f"*{run_id}*{stage}*"
    found = list(logs_dir.glob(pattern))
    if not found:
        typer.echo(f"No log files matching run {run_id[:8]}.")
        return
    for log_file in sorted(found):
        typer.echo(f"=== {log_file.name} ===")
        typer.echo(log_file.read_text(encoding="utf-8", errors="replace"))


@app.command("compare")
def run_compare(
    run_id_a: str = typer.Argument(...),
    run_id_b: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Compare two runs: workspace delta + stage hash differences."""
    city_dir = _resolve(city)
    result = _svc(city_dir).compare_runs(run_id_a, run_id_b)

    delta = result["config_diff"]
    typer.echo("=== Config Diff ===")
    if not delta:
        typer.echo("  (no differences)")
    else:
        typer.echo(f"{'STAGE':<20} {'KEY':<24} {'RUN A':<24} RUN B")
        for d in delta:
            typer.echo(f"{d['stage'] or ''!s:<20} {d['param_key']:<24} {d['run_a']!s:<24} {d['run_b']}")

    stage_diff = result["stage_diff"]
    typer.echo("\n=== Stage Hashes ===")
    typer.echo(f"{'STAGE':<20} {'MATCH':<8} {'HASH A':<16} HASH B")
    for s in stage_diff:
        match = "=" if s["match"] else "≠"
        ha = (s["hash_a"] or "—")[:12]
        hb = (s["hash_b"] or "—")[:12]
        typer.echo(f"{s['stage_name']:<20} {match:<8} {ha:<16} {hb}")


@app.command("delete")
def run_delete(
    run_id: str = typer.Argument(...),
    yes: bool = typer.Option(False, "--yes", "-y"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Delete a run and its exclusively-owned computed stages."""
    from bikescore_app.bna.services.run_service import RunProtectedError
    city_dir = _resolve(city)
    if not yes:
        typer.confirm(f"Delete run {run_id}?", abort=True)
    try:
        _svc(city_dir).delete_run(run_id)
        typer.echo(f"Deleted: {run_id}")
    except RunProtectedError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)


@app.command("protect")
def run_protect(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Protect a run from deletion."""
    _svc(_resolve(city)).protect(run_id)
    typer.echo(f"Protected: {run_id}")


@app.command("unprotect")
def run_unprotect(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Remove protection from a run."""
    _svc(_resolve(city)).unprotect(run_id)
    typer.echo(f"Unprotected: {run_id}")


@app.command("tag")
def run_tag(
    run_id: str = typer.Argument(...),
    tags: list[str] = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Set tags on a run (replaces existing tags)."""
    _svc(_resolve(city)).tag(run_id, tags)
    typer.echo(f"Tags set: {tags}")


@app.command("dependents")
def run_dependents(
    run_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List runs that reuse stages computed in this run."""
    city_dir = _resolve(city)
    deps = _svc(city_dir).get_dependents(run_id)
    if json_out:
        _json_out(deps)
        return
    if not deps:
        typer.echo("No dependent runs.")
        return
    for d in deps:
        typer.echo(f"{d.run_id}  {d.status}  {_fmt_dt(d.created_at)}")
