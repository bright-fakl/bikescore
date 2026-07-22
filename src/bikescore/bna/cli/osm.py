"""bikescore osm — manage the regional PBF download cache."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from bikescore.bna.settings import load_settings

app = typer.Typer(help="Manage the OSM download cache.")


def _pbf_cache_dir() -> Path:
    return load_settings().pbf_cache_dir


@app.command("list")
def pbf_list(
    json_output: bool = typer.Option(False, "--json", help="Output as JSON."),
) -> None:
    """List all cached regional PBF files."""
    from bikescore_bna.acquire import list_cached_pbfs

    cache_dir = _pbf_cache_dir()
    if not cache_dir.exists():
        if json_output:
            typer.echo("[]")
        else:
            typer.echo(f"Cache directory does not exist: {cache_dir}")
        return

    entries = list_cached_pbfs(cache_dir)
    if not entries:
        if json_output:
            typer.echo("[]")
        else:
            typer.echo("No PBF files in cache.")
        return

    if json_output:
        typer.echo(json.dumps([
            {
                "path": str(e.path),
                "url": e.url,
                "downloaded_at": e.downloaded_at,
                "size_mb": round(e.size_bytes / 1024 / 1024, 1),
                "sha256": e.sha256,
            }
            for e in entries
        ], indent=2))
        return

    for e in entries:
        size_mb = e.size_bytes / 1024 / 1024
        name = e.path.name
        source = e.url or "(no sidecar)"
        date = e.downloaded_at or "unknown"
        typer.echo(f"{name}  {size_mb:.1f} MB  {date}  {source}")


@app.command("gc")
def pbf_gc(
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be deleted without deleting."),
    region: str | None = typer.Option(
        None, "--region",
        help="Only consider PBFs whose URL contains this string (e.g. 'colorado', 'us/colorado').",
    ),
    country: str | None = typer.Option(
        None, "--country",
        help="Only consider PBFs whose URL contains '/{country}/' (e.g. 'us', 'germany').",
    ),
) -> None:
    """Delete cached PBF files not referenced by any dataset.

    Referencing is determined by sha256: any data_files row with role='osm' in any
    city's metadata.db under project_root that records a matching
    source_content_hash keeps the file.
    Use --region to restrict which cached files are candidates (e.g. after
    deleting a country's cities you no longer need), without risking removal
    of files still used by other regions.
    """
    from bikescore_bna.acquire import list_cached_pbfs

    from bikescore.bna.services.dataset_service import referenced_pbf_sha256s

    cache_dir = _pbf_cache_dir()
    if not cache_dir.exists():
        typer.echo("Cache directory does not exist — nothing to do.")
        return

    project_root = load_settings().project_root
    # Always scan the full project_root so we never delete a PBF that another
    # city still references, regardless of any --region filter.
    referenced = referenced_pbf_sha256s(project_root)

    entries = list_cached_pbfs(cache_dir)

    if country:
        needle = f"/{country.lower()}/"
        entries = [e for e in entries if needle in e.url.lower()]
        if not entries:
            typer.echo(f"No cached PBFs match --country '{country}'.")
            return
    if region:
        entries = [e for e in entries if region.lower() in e.url.lower()]
        if not entries:
            typer.echo(f"No cached PBFs match --region '{region}'.")
            return

    orphans = [e for e in entries if e.sha256 not in referenced]

    if not orphans:
        typer.echo("No unreferenced PBF files — cache is clean.")
        return

    total_mb = sum(e.size_bytes for e in orphans) / 1024 / 1024
    action = "Would delete" if dry_run else "Deleting"
    typer.echo(f"{action} {len(orphans)} file(s) ({total_mb:.1f} MB):")

    for e in orphans:
        typer.echo(f"  {e.path.name}  ({e.url or 'no url'})")
        if not dry_run:
            e.path.unlink(missing_ok=True)
            sidecar = Path(str(e.path) + ".meta.json")
            sidecar.unlink(missing_ok=True)

    if dry_run:
        typer.echo("Dry run — nothing deleted. Re-run without --dry-run to remove.")


@app.command("download")
def pbf_download(
    region: str = typer.Option(..., "--region", help="State/region name (e.g. 'colorado')."),
    country: str = typer.Option(..., "--country", help="Country name (e.g. 'united states')."),
    force: bool = typer.Option(False, "--force", help="Re-download even if a cached copy exists."),
) -> None:
    """Download a regional PBF directly into the shared cache."""
    from bikescore_bna.acquire import (
        _GEOFABRIK_BASE,
        AcquireConfig,
        _download_pbf_by_url,
        _geofabrik_url_for,
    )

    config = AcquireConfig(pbf_cache_dir=_pbf_cache_dir(), force_download=force)
    url = _geofabrik_url_for(country, region, _GEOFABRIK_BASE)
    cache_path, meta = _download_pbf_by_url(url, config)
    typer.echo(f"PBF cached at: {cache_path}")
    typer.echo(f"  size: {meta.size_bytes / 1024 / 1024:.1f} MB")
    typer.echo(f"  sha256: {meta.sha256}")
