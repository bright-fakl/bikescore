"""App-side export orchestration: resolve a stored run's outputs into a core ``ExportContext``.

The scoring core (``bikescore.export``) owns the export *targets* and *bundles* and their
``ScoreResult``-shaped writer (``export_target`` / ``export_bundle`` over a live
``score_city`` result). This module is the orchestration half: it resolves the per-stage
output directories + dataset inputs of a **stored** run from the workspace run store, and
assembles them into the same core :class:`~bikescore.export.ExportContext` the target build
callables consume. The web GeoJSON endpoint and the ``bikescore export`` CLI both drive
targets over past runs through here.

It re-exports the core registry/writer primitives so the web/CLI have a single import
surface, and adds run-store resolution (``build_export_context(city_dir, run_id)``),
calver output-directory creation, and the thin ``write_export_target`` writer.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

# Re-export the core export primitives (targets register at import of ``bikescore.export``).
from bikescore.export import (  # noqa: F401
    _EXPORT_BUNDLES,
    _EXPORT_TARGETS,
    DEFAULT_FORMATS,
    ExportBundle,
    ExportContext,
    ExportTarget,
    StageOutputNotFoundError,
    _resolve_requires,
    _to_wgs84,
    _write_readme,
    _write_target,
    list_export_bundles,
    list_export_targets,
    target_bundles,
    validate_target_formats,
)

if TYPE_CHECKING:
    from bikescore.city import CityIdentity

_logger = logging.getLogger("bikescore")


class NoRunsFoundError(FileNotFoundError):
    """Raised when a city has no pipeline runs at all."""


# ── Run-store resolution ──────────────────────────────────────────────────────


def resolve_run_id(city_dir: Path, run_id: str | None) -> str:
    """Default to the most recent run for ``city_dir``.

    Raises :class:`NoRunsFoundError` (naming the city) if it has no runs at all.
    """
    if run_id is not None:
        return run_id

    from bikescore_app.bna.services.run_service import RunService

    runs = RunService(city_dir).list_runs()
    if not runs:
        raise NoRunsFoundError(
            f"No pipeline runs found for city at {city_dir!s}. Run the pipeline first."
        )
    return runs[0].run_id


def resolve_stage_dir(city_dir: Path, stage_name: str, run_id: str) -> Path:
    """Return the output directory of the stage version used by ``run_id``.

    Raises :class:`StageOutputNotFoundError` if the stage was not computed for the run.
    """
    from bikescore_app.bna.services.stage_service import StageService

    versions = StageService(city_dir).list_stages(run_id=run_id, stage_name=stage_name)
    if not versions:
        raise StageOutputNotFoundError(
            f"stage {stage_name!r} was not computed as part of run {run_id!r}."
        )
    return city_dir / versions[0].output_directory


def resolve_dataset_path(city_dir: Path, run_id: str, role: str) -> Path | None:
    """Resolve a dataset input (e.g. ``boundary``) to the path the run used.

    Returns ``None`` if the run did not resolve this dataset role.
    """
    from bikescore_app.bna.services.dataset_service import DatasetService
    from bikescore_app.bna.services.run_service import RunService

    run_datasets = RunService(city_dir).get_run_datasets(run_id)
    match = next((rd for rd in run_datasets if rd.source_name == role), None)
    if match is None:
        return None

    svc = DatasetService(city_dir)
    dataset = svc.get_dataset(match.dataset_id)
    file_id = dataset.files.get(role)
    if file_id is None:
        return None
    data_file = svc.get_data_file(file_id)
    return city_dir / data_file.local_file_path


def build_export_context(city_dir: Path, run_id: str | None) -> ExportContext:
    """Build a core :class:`ExportContext` from a stored run's outputs.

    Resolves ``run_id`` (default: latest run; :class:`NoRunsFoundError` if the city has
    none) and rebuilds the effective ``BNAConfig`` via the layered resolver from the
    run's recorded snapshot (scenario stack + ``--set``), so export runs on the same
    effective config the pipeline did. Falls back to the current city config if the
    snapshot is unavailable.
    """
    import bikescore.stages  # noqa: F401 — ensure export targets are registered
    from bikescore.city import load_city

    from bikescore_app.bna.config_resolver import resolve_config
    from bikescore_app.bna.services.run_service import RunService
    from bikescore_app.bna.services.stage_service import StageService

    resolved_run_id = resolve_run_id(city_dir, run_id)
    city = load_city(city_dir)

    scenarios = None
    run_set = None
    dataset_roles: list[str] = []
    try:
        run_svc = RunService(city_dir)
        snapshot = run_svc.get_run(resolved_run_id).config_snapshot or {}
        scenarios = snapshot.get("scenarios")
        run_set = snapshot.get("set")
        dataset_roles = [rd.source_name for rd in run_svc.get_run_datasets(resolved_run_id)]
    except Exception:
        pass

    config, _ = resolve_config(city_dir, run_scenarios=scenarios, run_set=run_set)

    stage_dirs: dict[str, Path] = {}
    for st in StageService(city_dir).list_stages(run_id=resolved_run_id):
        stage_dirs.setdefault(st.stage_name, city_dir / st.output_directory)

    dataset_paths: dict[str, Path] = {}
    for role in {"osm", "boundary", *dataset_roles}:
        path = resolve_dataset_path(city_dir, resolved_run_id, role)
        if path is not None:
            dataset_paths[role] = path

    return ExportContext(
        stage_dirs=stage_dirs,
        dataset_paths=dataset_paths,
        city=city,
        config=config,
    )


# ── Writer + output directory helpers ─────────────────────────────────────────


def write_export_target(
    target: ExportTarget,
    ctx: ExportContext,
    dest_dir: Path,
    formats: list[str],
    filename_stem: str | None = None,
    reserved_stems: set[str] | None = None,
) -> list[Path]:
    """Build ``target`` over ``ctx`` and write it flat into ``dest_dir``.

    Thin wrapper over the core writer; ``formats`` must already have passed
    :func:`validate_target_formats`.
    """
    return _write_target(target, ctx, dest_dir, formats, filename_stem, reserved_stems)


def calver_revision(dirs: list[Path]) -> int:
    """Return the next micro revision number given a list of existing calver dirs."""
    with_micro = [int(d.suffixes[-1].replace(".", "")) for d in dirs if len(d.suffixes) == 2]
    if not with_micro:
        return 1
    return max(with_micro) + 1


def create_calver_directory(
    city: CityIdentity, base_dir: Path, variant: str | None = None
) -> Path:
    """Create and return the calver-versioned output directory ``{base_dir}/{YY.MM}[.N]``.

    Appends ``.1``, ``.2``, … if the current month directory already exists. Pass
    ``variant`` to suffix the version as ``{YY.MM}@{variant}``.
    """
    today = date.today()
    calver = today.strftime("%y.%m")
    suffix = f"@{variant}" if variant else ""

    versioned = base_dir / f"{calver}{suffix}"

    dirs = list(base_dir.glob(f"{calver}{suffix}*"))
    if dirs and versioned in dirs:
        rev = calver_revision(dirs)
        versioned = base_dir / f"{calver}{suffix}.{rev}"

    versioned.mkdir(parents=True, exist_ok=True)
    return versioned
