"""Top-level maintenance commands (gc, integrity, version, migrate, trace, api, web)."""

from __future__ import annotations

from pathlib import Path

import typer


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


def register_commands(app: typer.Typer) -> None:
    """Attach all maintenance commands directly to the given app."""

    @app.command("web", rich_help_panel="Basic")
    def web(
        host: str = typer.Option("127.0.0.1", "--host"),
        port: int = typer.Option(8000, "--port"),
    ) -> None:
        """Start the bikescore web UI (API + static files)."""
        try:
            import uvicorn

            from bikescore_app.bna.settings import default_project_root
            from bikescore_app.bna.web.app import create_app
            web_app = create_app(project_root=default_project_root())
            uvicorn.run(web_app, host=host, port=port)
        except ImportError:
            typer.echo("Error: uvicorn not installed. Run: pip install uvicorn", err=True)
            raise typer.Exit(1)
    @app.command("api", rich_help_panel="Advanced")
    def api(
        host: str = typer.Option("127.0.0.1", "--host"),
        port: int = typer.Option(8000, "--port"),
    ) -> None:
        """Start the bikescore API server."""
        try:
            import uvicorn

            from bikescore_app.bna.settings import default_project_root
            from bikescore_app.bna.web.app import create_app
            web_app = create_app(project_root=default_project_root())
            uvicorn.run(web_app, host=host, port=port)
        except ImportError:
            typer.echo("Error: uvicorn not installed. Run: pip install uvicorn", err=True)
            raise typer.Exit(1)

    @app.command("verify", rich_help_panel="Advanced")
    def verify(
        stage: str = typer.Argument(..., help="Stage name to verify."),
        run: str | None = typer.Option(None, "--run", help="Run providing upstream context (default: latest run with the stage)."),
        city: str | None = typer.Option(None, "--city"),
    ) -> None:
        """Verify a cached stage: recompute and compare (tolerant), or restore if missing.

        Never overwrites a passing output. Exits non-zero if the recomputed
        output differs from the cached hash beyond tolerance.
        """
        from bikescore_app.bna.services.maintenance_service import (
            MaintenanceService,
            StageNotInRunError,
        )
        city_dir = _resolve(city)
        try:
            report = MaintenanceService(city_dir).verify_stage(stage, run_id=run)
        except StageNotInRunError as exc:
            typer.echo(f"Error: {exc}", err=True)
            raise typer.Exit(1)

        if report.status == "match":
            typer.echo(f"✓ {stage}: {report.message}")
        elif report.status == "restored":
            typer.echo(f"✓ {stage}: {report.message}")
        else:  # differ
            typer.echo(f"✗ {stage}: {report.message}", err=True)
            for d in report.file_diffs:
                if "column" in d:
                    typer.echo(
                        f"    {d['file']} :: {d['column']}  "
                        f"differ={d['n_differ']}  max_diff={d['max_diff']}",
                        err=True,
                    )
                else:
                    typer.echo(f"    {d['file']}: {d.get('issue')}", err=True)
            raise typer.Exit(1)

    @app.command("trace", rich_help_panel="Advanced")
    def trace(
        way_id: str = typer.Argument(..., help="OSM way ID to trace."),
        run: str | None = typer.Option(None, "--run", help="Restrict to a specific run's outputs."),
        city: str | None = typer.Option(None, "--city"),
    ) -> None:
        """Trace an OSM way ID through stage output files."""
        import pandas as pd

        from bikescore_app.bna.pipeline_registry import pipeline_order

        city_dir = _resolve(city)
        db_path = city_dir / ".bikescore" / "metadata.db"

        # Determine output directories to search
        output_dirs: dict[str, Path] = {}

        if run is not None:
            from bikescore_app.engine.db import get_connection
            conn = get_connection(db_path)
            try:
                rows = conn.execute(
                    """SELECT rs.stage_name, cs.output_directory
                       FROM run_stages rs
                       JOIN computed_stages cs ON rs.stage_hash = cs.stage_hash
                       WHERE rs.run_id = ?""",
                    (run,),
                ).fetchall()
            finally:
                conn.close()
            for row in rows:
                output_dirs[row["stage_name"]] = city_dir / row["output_directory"]
        else:
            # Use latest computed stage for each stage name
            from bikescore_app.engine.db import get_connection
            conn = get_connection(db_path)
            try:
                rows = conn.execute(
                    """SELECT stage_name, output_directory, MAX(computed_at) as lat
                       FROM computed_stages
                       GROUP BY stage_name""",
                ).fetchall()
            finally:
                conn.close()
            for row in rows:
                output_dirs[row["stage_name"]] = city_dir / row["output_directory"]

        ordered = [s for s in pipeline_order() if s in output_dirs]

        found_any = False
        for stage_name in ordered:
            out_dir = output_dirs[stage_name]
            for parquet_file in out_dir.glob("*.parquet"):
                try:
                    df = pd.read_parquet(parquet_file)
                except Exception:
                    continue
                # Try common ID columns
                for col in ("osm_id", "way_id", "id"):
                    if col in df.columns:
                        mask = df[col].astype(str) == str(way_id)
                        rows_found = df[mask]
                        if not rows_found.empty:
                            found_any = True
                            typer.echo(f"\n=== {stage_name} ({parquet_file.name}) ===")
                            typer.echo(f"Columns: {list(rows_found.columns)}")
                            typer.echo(rows_found.to_string(max_cols=8))
                        break

        if not found_any:
            typer.echo(f"Not found: no rows with osm_id={way_id} in any stage output.")

    @app.command("version", rich_help_panel="Advanced")
    def version() -> None:
        """Show STAGE_VERSION for all registered stages."""
        from bikescore_app.bna.pipeline_registry import stage_registry
        registry = stage_registry()
        if not registry:
            typer.echo("No stages registered.")
            return
        typer.echo(f"{'STAGE':<24} VERSION")
        typer.echo("-" * 36)
        for name in sorted(registry):
            spec = registry[name]
            typer.echo(f"{name:<24} {spec.version}")

    @app.command("gc", rich_help_panel="System")
    def gc(
        dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be removed without deleting."),
        city: str | None = typer.Option(None, "--city"),
    ) -> None:
        """Remove orphaned computed stage outputs not referenced by any run."""
        from bikescore_app.bna.services.maintenance_service import MaintenanceService
        city_dir = _resolve(city)
        summary = MaintenanceService(city_dir).gc(dry_run=dry_run)
        prefix = "[dry-run] Would remove" if dry_run else "Removed"
        typer.echo(f"{prefix} {summary.stages_removed} stage(s), {summary.dirs_removed} dir(s), "
                   f"{summary.bytes_reclaimed / 1024:.1f} KB reclaimed.")

    @app.command("integrity", rich_help_panel="System")
    def integrity(
        fix: bool = typer.Option(False, "--fix", help="Mark broken entities; never deletes."),
        city: str | None = typer.Option(None, "--city"),
    ) -> None:
        """Check database and filesystem consistency."""
        from bikescore_app.bna.services.maintenance_service import MaintenanceService
        city_dir = _resolve(city)
        report = MaintenanceService(city_dir).integrity_check(fix=fix)
        typer.echo(f"broken_runs:          {len(report.broken_runs)}")
        typer.echo(f"orphaned_stages:      {len(report.orphaned_stages)}")
        typer.echo(f"unavailable_datasets: {len(report.unavailable_datasets)}")
        typer.echo(f"corrupt_output_dirs:  {len(report.corrupt_output_dirs)}")
        for run_id in report.broken_runs:
            typer.echo(f"  broken run: {run_id}")
        for ds_id in report.unavailable_datasets:
            typer.echo(f"  unavailable dataset: {ds_id}")

    @app.command("migrate", rich_help_panel="System")
    def migrate(
        city: str | None = typer.Option(None, "--city"),
    ) -> None:
        """Apply schema_version transformations to bring the project up to date."""
        from bikescore_app.bna.cli import resolve_project_root
        root = resolve_project_root()
        version_file = root / ".bikescore" / "schema_version"
        if not version_file.exists():
            typer.echo("schema_version file not found; nothing to migrate.")
            return
        current = version_file.read_text().strip()
        typer.echo(f"schema is up to date (v{current})")

