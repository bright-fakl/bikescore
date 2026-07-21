"""Shared helpers for web route modules."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException, Request

from bikescore_app.bna.services.dataset_service import DatasetService
from bikescore_app.bna.services.maintenance_service import MaintenanceService
from bikescore_app.bna.services.run_service import RunService
from bikescore_app.bna.services.stage_service import StageService
from bikescore_app.bna.web.schemas import WorkspaceResponse


def _project_dir(request: Request, slug: str) -> Path:
    """Return the project directory for a city."""
    return request.app.state.project_root / slug


def _city_dir(request: Request, slug: str) -> Path:
    """Return the project directory for a city, raising 404 if it doesn't exist."""
    city_dir = _project_dir(request, slug)
    if not city_dir.exists():
        raise HTTPException(status_code=404, detail=f"City '{slug}' not found")
    return city_dir


def _run_service(request: Request, slug: str) -> RunService:
    return RunService(_city_dir(request, slug))


def _stage_service(request: Request, slug: str) -> StageService:
    return StageService(_city_dir(request, slug))


def _dataset_service(request: Request, slug: str) -> DatasetService:
    return DatasetService(_city_dir(request, slug))


def _maintenance_service(request: Request, slug: str) -> MaintenanceService:
    return MaintenanceService(_city_dir(request, slug))


class _CityConfigOps:
    """Adapter exposing config mutations against the new bikescore.yaml model.

    Replaces the old WorkspaceOps (config/-folder writer). City overrides are
    scalar-only; rulesets/destinations are scenario-managed (redesigned in 30g).
    """

    def __init__(self, city_dir: Path) -> None:
        self.city_dir = city_dir

    def set_active_dataset(self, dataset_id: str) -> None:
        from bikescore_app.bna.city_config import set_active_dataset

        set_active_dataset(self.city_dir, dataset_id)

    def set_param(self, namespace: str, key: str, value) -> None:
        from bikescore_app.bna.city_config import load_city_config, save_city_config

        config = load_city_config(self.city_dir)
        config.overrides.setdefault(namespace, {})[key] = value
        save_city_config(self.city_dir, config)  # validates scalar-only

    def reset(self) -> None:
        from bikescore_app.bna.city_config import load_city_config, save_city_config

        config = load_city_config(self.city_dir)
        config.overrides = {}
        save_city_config(self.city_dir, config)


def _ops(city_dir: Path) -> _CityConfigOps:
    return _CityConfigOps(city_dir)


def _effective_config_namespaces(city_dir: Path) -> dict:
    """Return the city's effective config as a namespace-keyed dict."""
    import bikescore.stages  # noqa: F401  ensure stages registered

    from bikescore_app.bna.config_resolver import effective_namespace_params, resolve_config

    config, _ = resolve_config(city_dir)
    return effective_namespace_params(config)


def _strip_rulesets(obj):
    """Drop long serialized-RuleSet strings from a config slice for display."""
    if isinstance(obj, str):
        return None if len(obj) > 200 else obj
    if isinstance(obj, dict):
        result = {}
        for k, v in obj.items():
            cleaned = _strip_rulesets(v)
            if cleaned is not None or not isinstance(v, str):
                result[k] = cleaned
        return result
    return obj


def _workspace_to_response(city_dir: Path) -> WorkspaceResponse:
    """Build the workspace/config response from the effective layered config."""
    from bikescore_app.bna.city_config import city_config_path, load_active_dataset_id

    params = _strip_rulesets(_effective_config_namespaces(city_dir)) or {}

    cfg_file = city_config_path(city_dir)
    mtime = cfg_file.stat().st_mtime if cfg_file.exists() else city_dir.stat().st_mtime
    modified_at = datetime.fromtimestamp(mtime, tz=UTC).isoformat()

    return WorkspaceResponse(
        dataset_id=load_active_dataset_id(city_dir),
        params=params,
        rule_sets={},
        modified_at=modified_at,
    )
