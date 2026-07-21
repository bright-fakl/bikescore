"""Schema version marker for bikescore project roots."""
from __future__ import annotations

import json
from pathlib import Path

CURRENT_SCHEMA_VERSION = 1


def _marker_path(project_root: Path) -> Path:
    return project_root / ".bikescore"


def init_project_root(path: Path) -> None:
    """Write schema marker to project_root/.bikescore. No-op if it already exists with the same version."""
    path.mkdir(parents=True, exist_ok=True)
    marker = _marker_path(path)
    if not marker.exists():
        marker.write_text(json.dumps({"schema_version": CURRENT_SCHEMA_VERSION}, indent=2))


def read_schema_version(path: Path) -> int:
    """Read schema_version from project_root/.bikescore; return 0 if absent."""
    marker = _marker_path(path)
    if not marker.exists():
        return 0
    try:
        return int(json.loads(marker.read_text()).get("schema_version", 0))
    except Exception:
        return 0


def init_global_settings() -> None:
    """Write ~/.config/bikescore/settings.toml with schema_version=1 if not present."""
    settings_dir = Path.home() / ".config" / "bikescore"
    settings_file = settings_dir / "settings.toml"
    if not settings_file.exists():
        settings_dir.mkdir(parents=True, exist_ok=True)
        settings_file.write_text("schema_version = 1\n")


def check_schema_version(path: Path) -> None:
    """Validate schema version; print error and exit 1 on mismatch or missing marker."""
    import sys

    v = read_schema_version(path)
    if v == 0:
        print(
            "No schema marker found. If this is an existing project, wipe data and run "
            "`bikescore init`. If new, run `bikescore init`."
        )
        sys.exit(1)
    if v < CURRENT_SCHEMA_VERSION:
        print(
            f"Schema v{v} detected. Run `bikescore migrate` to upgrade, or wipe data and "
            "re-run `bikescore init`."
        )
        sys.exit(1)
