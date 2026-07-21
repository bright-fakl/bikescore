"""City config commands (bikescore city config: scenario, dataset, scalar overrides)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import typer

app = typer.Typer(help="Manage per-city configuration (bikescore.yaml).")


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


@app.command("show")
def workspace_show(
    provenance: bool = typer.Option(False, "--provenance", help="Show which layer set each entry."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Show the effective layered config (defaults ⊕ scenarios ⊕ overrides)."""
    import bikescore.stages  # noqa: F401

    from bikescore_app.bna.city_config import load_city_config
    from bikescore_app.bna.config_resolver import effective_namespace_params, resolve_config
    from bikescore_app.bna.web.routes._helpers import _strip_rulesets

    city_dir = _resolve(city)
    city_cfg = load_city_config(city_dir)
    config, prov = resolve_config(city_dir)

    typer.echo("=== City file (bikescore.yaml) ===")
    typer.echo(f"  scenario: {city_cfg.base}")
    typer.echo(f"  dataset: {city_cfg.dataset or '(none)'}")
    typer.echo(f"  overrides: {json.dumps(city_cfg.overrides) if city_cfg.overrides else '(none)'}")

    typer.echo("\n=== Effective config ===")
    params = _strip_rulesets(effective_namespace_params(config))
    typer.echo(json.dumps(params, indent=2, default=str))

    typer.echo("\n=== Provenance ===")
    if prov:
        for entry, layer in sorted(prov.items()):
            typer.echo(f"  {entry}: {layer}")
    else:
        typer.echo("  (all defaults)")


@app.command("set")
def workspace_set(
    namespace: str = typer.Argument(..., help="Config namespace (e.g. 'imputation')."),
    key: str = typer.Argument(..., help="Scalar override key."),
    value: str = typer.Argument(..., help="Scalar value."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Set a scalar city override (namespace.key = value) in bikescore.yaml."""
    from bikescore_app.bna.city_config import CityConfigError, load_city_config, save_city_config

    city_dir = _resolve(city)
    coerced: object = value
    if value.lower() == "true":
        coerced = True
    elif value.lower() == "false":
        coerced = False
    else:
        try:
            coerced = int(value)
        except ValueError:
            try:
                coerced = float(value)
            except ValueError:
                pass

    config = load_city_config(city_dir)
    config.overrides.setdefault(namespace, {})[key] = coerced
    try:
        save_city_config(city_dir, config)
    except CityConfigError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Set {namespace}.{key} = {coerced!r}")


@app.command("set-dataset")
def workspace_set_dataset(
    dataset_ref: str = typer.Argument(..., help="dataset_id, name, or 'last'."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Resolve dataset_ref and write it as the active dataset in bikescore.yaml."""
    from bikescore_app.bna.city_config import set_active_dataset
    from bikescore_app.bna.services.dataset_service import DatasetNotFoundError, DatasetService

    city_dir = _resolve(city)
    try:
        ds = DatasetService(city_dir).resolve_dataset_ref(dataset_ref)
    except DatasetNotFoundError:
        typer.echo(f"Dataset not found: {dataset_ref}", err=True)
        raise typer.Exit(1)

    set_active_dataset(city_dir, ds.dataset_id)
    typer.echo(f"Active dataset: {ds.dataset_id}" + (f" ({ds.name})" if ds.name else ""))


@app.command("reset")
def workspace_reset(
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Clear all scalar city overrides (back to the scenario-stack defaults)."""
    from bikescore_app.bna.city_config import load_city_config, save_city_config

    city_dir = _resolve(city)
    config = load_city_config(city_dir)
    config.overrides = {}
    save_city_config(city_dir, config)
    typer.echo("Cleared city overrides.")


@app.command("edit")
def workspace_edit(
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Open bikescore.yaml in $EDITOR."""
    from bikescore_app.bna.city_config import city_config_path

    city_dir = _resolve(city)
    editor = os.environ.get("EDITOR", "vi")
    os.execvp(editor, [editor, str(city_config_path(city_dir))])


@app.command("flatten")
def config_flatten(
    name: str = typer.Argument(..., help="Scenario name to write."),
    city: str | None = typer.Option(None, "--city"),
    complete: bool = typer.Option(
        True,
        "--complete/--sparse",
        help="Write a complete frozen snapshot (default) or sparse diff.",
    ),
) -> None:
    """Flatten city's effective config to a scenario (alias for 'scenario save').

    Resolves the full effective config (scenario + city overrides)
    and writes it as a new user scenario. --complete (default) writes all fields
    explicitly; --sparse writes only the delta vs package defaults.
    """
    from bikescore_app.bna.scenarios import save_scenario

    city_dir = _resolve(city)
    from bikescore_app.bna.cli import resolve_project_root

    save_scenario(resolve_project_root(), name, city_dir, complete=complete)
    kind = "complete" if complete else "sparse"
    typer.echo(f"Saved {kind} scenario {name!r} from {city_dir}")
