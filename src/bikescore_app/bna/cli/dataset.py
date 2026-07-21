"""Dataset management commands."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

import typer

app = typer.Typer(help="Manage source datasets.")


def _svc(city_dir: Path):
    from bikescore_app.bna.services.dataset_service import DatasetService
    return DatasetService(city_dir)


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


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
def dataset_list(
    city: str | None = typer.Option(None, "--city", help="City slug."),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """List dataset combinations for a city."""
    city_dir = _resolve(city)
    datasets = _svc(city_dir).list_datasets()
    if json_out:
        _json_out(datasets)
        return
    if not datasets:
        typer.echo("No datasets.")
        return
    typer.echo(f"{'ID':<28} {'NAME':<20} {'PROTECTED':<10} {'FILES'}")
    typer.echo("-" * 80)
    for ds in datasets:
        prot = "yes" if ds.protected else ""
        files = ", ".join(f"{role}={file_id[:8]}" for role, file_id in ds.files.items())
        typer.echo(f"{ds.dataset_id:<28} {(ds.name or ''):<20} {prot:<10} {files}")


@app.command("show")
def dataset_show(
    dataset_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show dataset details, including each file's role/vintage/path."""
    from bikescore_app.bna.services.dataset_service import DatasetNotFoundError
    city_dir = _resolve(city)
    svc = _svc(city_dir)
    try:
        ds = svc.get_dataset(dataset_id)
    except DatasetNotFoundError:
        typer.echo(f"Dataset not found: {dataset_id}", err=True)
        raise typer.Exit(1)
    for k, v in dataclasses.asdict(ds).items():
        if k == "files":
            continue
        typer.echo(f"  {k}: {v}")
    typer.echo("  files:")
    for role, file_id in ds.files.items():
        try:
            data_file = svc.get_data_file(file_id)
            typer.echo(
                f"    {role}: {file_id} (vintage={data_file.vintage_tag}, "
                f"path={data_file.local_file_path})"
            )
        except Exception:
            typer.echo(f"    {role}: {file_id}")


_MANUAL_ROLES = ("osm", "boundary", "census", "lodes_main", "lodes_aux")


def _register_manual_file(svc, city_dir: Path, role: str, path: Path, vintage_tag: str):
    """Dedup *path* against existing data_files; if new, copy it into datasets/
    using the manual naming convention (spec §2) and register it."""
    from bikescore.acquire import _sha256_file

    content_hash = _sha256_file(path)
    existing = svc.find_data_file(role, content_hash)
    if existing is not None:
        return existing

    datasets_dir = city_dir / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    dest = datasets_dir / f"manual-{role}-{vintage_tag}-{path.name}"
    if dest.exists():
        # Name collision with different content — disambiguate with hash8.
        dest = datasets_dir / f"manual-{role}-{vintage_tag}-{content_hash[:8]}-{path.name}"
    shutil.copy2(path, dest)
    return svc.register_file(
        role=role,
        origin="manual",
        vintage_tag=vintage_tag,
        local_file_path=str(dest.relative_to(city_dir)),
        content_hash=content_hash,
        size_mb=round(dest.stat().st_size / 1e6, 3),
    )


@app.command("acquire-manual")
def dataset_acquire_manual(
    osm: Path | None = typer.Option(None, "--osm", help="OSM PBF file."),
    osm_vintage: str | None = typer.Option(None, "--osm-vintage", help="Vintage tag for the OSM file."),
    boundary: Path | None = typer.Option(None, "--boundary", help="City boundary file."),
    boundary_vintage: str | None = typer.Option(None, "--boundary-vintage", help="Vintage tag for the boundary file."),
    census: Path | None = typer.Option(None, "--census", help="Census blocks file."),
    census_vintage: str | None = typer.Option(None, "--census-vintage", help="Vintage tag (census year)."),
    lodes_main: Path | None = typer.Option(None, "--lodes-main", help="LODES main (OD) file."),
    lodes_main_vintage: str | None = typer.Option(None, "--lodes-main-vintage", help="Vintage tag (LODES year)."),
    lodes_aux: Path | None = typer.Option(None, "--lodes-aux", help="LODES aux (OD) file."),
    lodes_aux_vintage: str | None = typer.Option(None, "--lodes-aux-vintage", help="Vintage tag (LODES year)."),
    base_dataset: str | None = typer.Option(None, "--base-dataset", help="Base dataset id, name, or 'last'."),
    name: str | None = typer.Option(None, "--name", help="Human-readable label."),
    description: str | None = typer.Option(None, "--description"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Register one or more manually-supplied files as data files, then create/reuse
    a dataset combining them with --base-dataset (or "last")."""
    from bikescore_app.bna.services.dataset_service import DatasetNotFoundError

    city_dir = _resolve(city)
    svc = _svc(city_dir)

    role_args = {
        "osm": (osm, osm_vintage),
        "boundary": (boundary, boundary_vintage),
        "census": (census, census_vintage),
        "lodes_main": (lodes_main, lodes_main_vintage),
        "lodes_aux": (lodes_aux, lodes_aux_vintage),
    }

    for role, (path, vintage_tag) in role_args.items():
        if (path is None) != (vintage_tag is None):
            raise typer.BadParameter(
                f"--{role.replace('_', '-')} and --{role.replace('_', '-')}-vintage "
                "must be supplied together."
            )

    supplied = {role: (path, vintage_tag) for role, (path, vintage_tag) in role_args.items() if path is not None}
    if not supplied:
        raise typer.BadParameter("At least one --<role> file must be supplied.")

    new_files: dict[str, str] = {}
    for role, (path, vintage_tag) in supplied.items():
        data_file = _register_manual_file(svc, city_dir, role, path, vintage_tag)
        new_files[role] = data_file.file_id

    try:
        base_files = svc.resolve_dataset_ref(base_dataset or "last").files
    except DatasetNotFoundError:
        base_files = {}

    files = {**base_files, **new_files}
    ds = svc.find_or_create_dataset(files, name=name, description=description)
    typer.echo(f"Dataset: {ds.dataset_id}" + (f" ({ds.name})" if ds.name else ""))
    for role, file_id in ds.files.items():
        typer.echo(f"  {role}: {file_id}")


@app.command("delete")
def dataset_delete(
    dataset_id: str = typer.Argument(...),
    cascade: bool = typer.Option(False, "--cascade", help="Also soft-delete dependent runs."),
    yes: bool = typer.Option(False, "--yes", "-y"),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Delete a dataset combination."""
    from bikescore_app.bna.services.dataset_service import (
        DatasetInUseError,
        DatasetNotFoundError,
        DatasetProtectedError,
    )
    city_dir = _resolve(city)
    if not yes:
        typer.confirm(f"Delete dataset {dataset_id}?", abort=True)
    try:
        _svc(city_dir).delete(dataset_id, cascade=cascade)
        typer.echo(f"Deleted: {dataset_id}")
    except DatasetProtectedError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)
    except DatasetInUseError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)
    except DatasetNotFoundError:
        typer.echo(f"Dataset not found: {dataset_id}", err=True)
        raise typer.Exit(1)


@app.command("protect")
def dataset_protect(
    dataset_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Protect a dataset from deletion."""
    _svc(_resolve(city)).protect(dataset_id)
    typer.echo(f"Protected: {dataset_id}")


@app.command("unprotect")
def dataset_unprotect(
    dataset_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Remove protection from a dataset."""
    _svc(_resolve(city)).unprotect(dataset_id)
    typer.echo(f"Unprotected: {dataset_id}")


@app.command("tag")
def dataset_tag(
    dataset_id: str = typer.Argument(...),
    tags: list[str] = typer.Argument(..., help="Tags (replaces existing)."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Set tags on a dataset (replaces existing tags)."""
    _svc(_resolve(city)).tag(dataset_id, tags)
    typer.echo(f"Tags set: {tags}")


@app.command("runs")
def dataset_runs(
    dataset_id: str = typer.Argument(...),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List runs that reference a dataset."""
    city_dir = _resolve(city)
    run_ids = _svc(city_dir).get_dependent_run_ids(dataset_id)
    if json_out:
        typer.echo(json.dumps(run_ids))
        return
    if not run_ids:
        typer.echo("No dependent runs.")
        return
    for rid in run_ids:
        typer.echo(rid)


@app.command("acquire")
def dataset_acquire(
    name: str | None = typer.Option(None, "--name", help="Dataset name."),
    description: str | None = typer.Option(None, "--description"),
    force: bool = typer.Option(False, "--force", help="Force re-download of regional PBF."),
    base_dataset: str | None = typer.Option(None, "--base-dataset", help="Base dataset id, name, or 'last'."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Run a full data acquisition (PBF, boundary, census, LODES) and register the result."""
    from bikescore_app.bna.services.acquire_service import AcquireService

    city_dir = _resolve(city)
    typer.echo("Acquiring data — this may take several minutes...")
    ds = AcquireService(city_dir).acquire(
        base_dataset=base_dataset, name=name, description=description, force=force,
    )
    typer.echo(f"Dataset: {ds.dataset_id}" + (f" ({ds.name})" if ds.name else ""))
    for role, file_id in ds.files.items():
        typer.echo(f"  {role}: {file_id}")
