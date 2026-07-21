"""Validate cached stage output against reference parquets."""

from __future__ import annotations

from pathlib import Path

import typer

app = typer.Typer(help="Validate stage output against reference parquets.")


@app.command("run")
def validate_run(
    stage_name: str = typer.Argument(..., help="Stage name (e.g. 'stress')."),
    run: str | None = typer.Option(None, "--run", help="Run ID (default: latest)."),
    reference_dir: Path | None = typer.Option(
        None, "--reference-dir", help="Reference parquet directory (default: tests/reference/{slug})."
    ),
    save_to: Path | None = typer.Option(None, "--save-to", help="Write markdown report to this path."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Compare a stage's cached output against reference parquets."""
    from bikescore_app.bna.cli import resolve_city_dir
    from bikescore_app.bna.services.validation_service import ValidationService

    city_dir = resolve_city_dir(city)

    svc = ValidationService(city_dir)
    try:
        report = svc.validate_stage(
            stage_name,
            reference_dir=reference_dir,
            run_id=run,
            save_to=save_to,
        )
    except (FileNotFoundError, KeyError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)

    report.print()
    if not report.passed:
        raise typer.Exit(1)
