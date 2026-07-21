"""Export pipeline outputs to GeoJSON/Shapefile/CSV via the export registry."""

from __future__ import annotations

from pathlib import Path

import typer

app = typer.Typer(help="Export pipeline outputs to GeoJSON/Shapefile/CSV.")


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


def _build_context(city: str | None, run: str | None):
    import bikescore.stages  # noqa: F401  (populate _EXPORT_TARGETS/_EXPORT_BUNDLES)

    from bikescore_app.bna.export_context import NoRunsFoundError, build_export_context

    city_dir = _resolve(city)
    try:
        return build_export_context(city_dir, run)
    except NoRunsFoundError as exc:
        raise typer.BadParameter(str(exc))


def _resolve_requires(ctx, target) -> None:
    from bikescore_app.bna.export_context import (
        StageOutputNotFoundError,
        resolve_dataset_path,
        resolve_stage_dir,
    )

    for entry in target.requires:
        if entry.startswith("dataset:"):
            dataset_name = entry[len("dataset:"):]
            if resolve_dataset_path(ctx.city_dir, ctx.run_id, dataset_name) is None:
                raise StageOutputNotFoundError(
                    f"dataset {dataset_name!r} not found for run {ctx.run_id!r}"
                )
        else:
            resolve_stage_dir(ctx.city_dir, entry, ctx.run_id)


@app.command("list")
def export_list(
    bundle: str | None = typer.Option(None, "--bundle", help="Filter to a bundle's targets."),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """List exportable targets, their owner stage, requirements, formats, and bundles."""
    import bikescore.stages  # noqa: F401

    from bikescore_app.bna.export_context import (
        _EXPORT_BUNDLES,
        _EXPORT_TARGETS,
        DEFAULT_FORMATS,
        target_bundle_filename,
        target_bundles,
    )

    if bundle is not None and bundle not in _EXPORT_BUNDLES:
        raise typer.BadParameter(
            f"Unknown bundle {bundle!r}. Known: {', '.join(sorted(_EXPORT_BUNDLES))}"
        )

    names = sorted(_EXPORT_BUNDLES[bundle].targets) if bundle else sorted(_EXPORT_TARGETS)

    rows = []
    for name in names:
        target = _EXPORT_TARGETS[name]
        formats = target.formats or DEFAULT_FORMATS[target.kind]
        if bundle is not None:
            formats = _EXPORT_BUNDLES[bundle].formats.get(name, formats)
        row = {
            "target": name,
            "owner_stage": target.owner_stage or "config",
            "requires": target.requires,
            "formats": formats,
            "bundles": target_bundles(name),
        }
        if bundle is not None:
            row["filename"] = target_bundle_filename(name, bundle)
        rows.append(row)

    if json_out:
        import json
        typer.echo(json.dumps(rows))
        return

    if bundle is not None:
        typer.echo(f"{'TARGET':<28} {'OWNER':<14} {'FILENAME':<32} {'FORMATS':<24} REQUIRES")
        typer.echo("-" * 110)
        for row in rows:
            typer.echo(
                f"{row['target']:<28} {row['owner_stage']:<14} {row['filename']:<32} "
                f"{', '.join(row['formats']):<24} {', '.join(row['requires'])}"
            )
    else:
        typer.echo(f"{'TARGET':<28} {'OWNER':<14} {'FORMATS':<24} {'BUNDLES':<10} REQUIRES")
        typer.echo("-" * 100)
        for row in rows:
            typer.echo(
                f"{row['target']:<28} {row['owner_stage']:<14} {', '.join(row['formats']):<24} "
                f"{', '.join(row['bundles']):<10} {', '.join(row['requires'])}"
            )


@app.command("target")
def export_target_cmd(
    name: str = typer.Argument(..., help="Export target name (see `export list`)."),
    to: Path = typer.Option(..., "--to", help="Destination directory."),
    file_format: str = typer.Option(..., "--format", help="geojson|shapefile|csv"),
    run: str | None = typer.Option(None, "--run", help="Run ID (default: latest run)."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Export a single target to a consumer format, written flat into `--to`."""
    import bikescore.stages  # noqa: F401

    from bikescore_app.bna.export_context import (
        _EXPORT_TARGETS,
        StageOutputNotFoundError,
        validate_target_formats,
        write_export_target,
    )

    if name not in _EXPORT_TARGETS:
        raise typer.BadParameter(
            f"Unknown export target {name!r}. Known: {', '.join(sorted(_EXPORT_TARGETS))}"
        )
    target = _EXPORT_TARGETS[name]

    try:
        validate_target_formats(target, [file_format])
    except ValueError as exc:
        raise typer.BadParameter(str(exc))

    ctx = _build_context(city, run)

    try:
        _resolve_requires(ctx, target)
    except StageOutputNotFoundError as exc:
        raise typer.BadParameter(str(exc))

    to.mkdir(parents=True, exist_ok=True)
    written = write_export_target(target, ctx, to, [file_format], reserved_stems=None)
    for path in written:
        typer.echo(f"Wrote {path}")


@app.command("bundle")
def export_bundle_cmd(
    name: str = typer.Argument(..., help="Export bundle name (e.g. 'bna')."),
    to: Path = typer.Option(..., "--to", help="Destination base directory."),
    run: str | None = typer.Option(None, "--run", help="Run ID (default: latest run)."),
    variant: str | None = typer.Option(None, "--variant"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Export a named bundle of targets into a CalVer-versioned directory under `--to`."""
    import logging

    from bikescore_app.bna.export_context import (
        _EXPORT_BUNDLES,
        _EXPORT_TARGETS,
        StageOutputNotFoundError,
        _write_readme,
        create_calver_directory,
        write_export_target,
    )

    if name not in _EXPORT_BUNDLES:
        raise typer.BadParameter(
            f"Unknown export bundle {name!r}. Known: {', '.join(sorted(_EXPORT_BUNDLES))}"
        )
    bundle = _EXPORT_BUNDLES[name]

    ctx = _build_context(city, run)

    dest_dir = to
    if bundle.versioned_dir:
        dest_dir = create_calver_directory(ctx.city, to, variant)

    reserved_stems = {
        bundle.targets[t] for t in bundle.targets if not _EXPORT_TARGETS[t].fan_out
    }

    skipped: list[str] = []
    logger = logging.getLogger("bikescore")

    for target_name, filename_stem in bundle.targets.items():
        target = _EXPORT_TARGETS[target_name]
        formats = bundle.formats.get(target_name, target.formats)

        try:
            _resolve_requires(ctx, target)
            write_export_target(target, ctx, dest_dir, formats, filename_stem, reserved_stems)
        except StageOutputNotFoundError as exc:
            if target_name in bundle.required:
                raise typer.Exit(1) from exc
            message = f"skipping {target_name}: {exc}"
            logger.warning(message)
            skipped.append(message)

    if bundle.write_readme:
        run_manifest = None
        try:
            from bikescore_app.bna.services.run_service import RunService
            run = RunService(ctx.city_dir).get_run(ctx.run_id)
            run_manifest = {
                "run_name": run.name,
                "run_id": run.run_id,
                "started_at": run.created_at,
                "status": run.status,
            }
        except Exception:
            run_manifest = None

        _write_readme(dest_dir, ctx.city, run_manifest=run_manifest, skipped=skipped or None)

    typer.echo(f"Exported bundle {name!r} -> {dest_dir}")


@app.command("bna")
def export_bna(
    to: Path = typer.Option(Path("./results"), "--to", help="Destination base directory."),
    run: str | None = typer.Option(None, "--run", help="Run ID (default: latest run)."),
    variant: str | None = typer.Option(None, "--variant"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Alias for `export bundle bna`."""
    export_bundle_cmd(name="bna", to=to, run=run, variant=variant, city=city)
