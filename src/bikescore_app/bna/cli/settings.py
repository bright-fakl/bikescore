"""bikescore settings — get/set global configuration."""

from __future__ import annotations

from pathlib import Path

import typer

from bikescore_app.bna.settings import load_settings, save_settings

app = typer.Typer(help="Get or set global bikescore settings.")

_KEYS = ("project_root", "pbf_cache_dir")


@app.command("show")
def settings_show() -> None:
    """Print current global settings."""
    s = load_settings()
    typer.echo(f"project_root  = {s.project_root}")
    typer.echo(f"pbf_cache_dir = {s.pbf_cache_dir}")


@app.command("set")
def settings_set(
    key: str = typer.Argument(help=f"Setting name: {', '.join(_KEYS)}"),
    value: str = typer.Argument(help="New value (path)"),
) -> None:
    """Set a global setting by name."""
    if key not in _KEYS:
        typer.echo(f"Unknown key '{key}'. Valid keys: {', '.join(_KEYS)}", err=True)
        raise typer.Exit(1)
    s = load_settings()
    setattr(s, key, Path(value).expanduser())
    save_settings(s)
    typer.echo(f"{key} = {getattr(s, key)}")


@app.command("get")
def settings_get(
    key: str = typer.Argument(help=f"Setting name: {', '.join(_KEYS)}"),
) -> None:
    """Print a single global setting."""
    if key not in _KEYS:
        typer.echo(f"Unknown key '{key}'. Valid keys: {', '.join(_KEYS)}", err=True)
        raise typer.Exit(1)
    s = load_settings()
    typer.echo(str(getattr(s, key)))
