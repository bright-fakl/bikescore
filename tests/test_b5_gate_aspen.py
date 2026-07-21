"""B5 headline gate — the CLI ``run`` and the web run-launch reproduce Aspen == A5 oracle.

Builds on the B4 service round-trip by driving the pipeline through the two *shells* 38k
adds:

* **CLI:** ``bikescore run new`` (the full 13-group CLI's launch command) computes Aspen to
  ``neighborhood``; every stage output of the recorded run is then validated against the
  frozen A5 oracle (== B4, but launched from the CLI).
* **Web (map/results):** the run-scoped GeoJSON layer endpoint builds a FeatureCollection off
  the *same* completed run through the app's ``export_context`` + core export targets — the
  results/map surface.
* **Web (launch):** a separate, cheap ``--until parse`` run driven through ``POST /run`` +
  polling proves the async prepare/execute path end to end without a 10-minute pipeline.

Skips when the Aspen inputs / core oracle are absent (same env vars as B4).
"""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path

import pytest
from bikescore import discover_inputs
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from bikescore_app.bna.city_config import CityConfig, save_city_config, set_active_dataset
from bikescore_app.bna.services import AcquireService, ValidationService
from bikescore_app.bna.web.app import create_app

_DEFAULT_DATASETS = Path(
    "/home/fabian/Projects/RideScore/BNA/bna-core-projects/aspen-colorado/datasets"
)
_DEFAULT_ORACLE = Path("/home/fabian/Projects/RideScore/BNA/bikescore/tests/oracle/aspen")
_CITY_TOML = (
    "[city]\n"
    "name = 'Aspen'\n"
    "slug = 'aspen-colorado'\n"
    "country = 'united states'\n"
    "region = 'Colorado'\n"
    "fips = '0803620'\n"
)


def _datasets_dir() -> Path | None:
    d = Path(os.environ.get("BIKESCORE_ASPEN_DATASETS", _DEFAULT_DATASETS))
    return d if d.is_dir() else None


def _oracle_dir() -> Path | None:
    d = Path(os.environ.get("BIKESCORE_ASPEN_ORACLE", _DEFAULT_ORACLE))
    return d if d.is_dir() else None


def _aspen_inputs() -> dict[str, Path] | None:
    d = _datasets_dir()
    if d is None:
        return None
    inputs = discover_inputs(d)
    return inputs if len(inputs) == 5 else None


pytestmark = [
    pytest.mark.integration,
    pytest.mark.slow,
    pytest.mark.skipif(
        _aspen_inputs() is None or _oracle_dir() is None,
        reason="Aspen inputs/oracle absent — set BIKESCORE_ASPEN_DATASETS / _ORACLE",
    ),
]


class _StubProvider:
    """An ``InputProvider`` that copies frozen inputs into ``out_dir`` (no download)."""

    def __init__(self, source_inputs: dict[str, Path]) -> None:
        self._source = source_inputs

    def acquire(self, city: object, out_dir: Path, *, force: bool = False) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for role, src in self._source.items():
            dest = Path(out_dir) / src.name
            shutil.copy2(src, dest)
            out[role] = dest
        return out


def _scaffold(root: Path, slug: str = "aspen-colorado") -> Path:
    city = root / slug
    city.mkdir(parents=True)
    (city / "city.toml").write_text(_CITY_TOML, encoding="utf-8")
    save_city_config(city, CityConfig(base="default"))
    inputs = _aspen_inputs()
    assert inputs is not None
    dataset = AcquireService(city).acquire(provider=_StubProvider(inputs))
    set_active_dataset(city, dataset.dataset_id)
    return city


# ── CLI run == oracle (the ~10-minute headline run) ───────────────────────────


@pytest.fixture(scope="module")
def cli_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, str]:
    """Launch a full Aspen run via ``bikescore run new``; returns (root, city_dir, run_id)."""
    root = tmp_path_factory.mktemp("aspen-cli")
    city = _scaffold(root)

    env = dict(os.environ, BIKESCORE_PROJECT_ROOT=str(root))
    result = CliRunner(env=env).invoke(
        __import__("bikescore_app.bna.cli", fromlist=["app"]).app,
        ["run", "new", "--city", "aspen-colorado", "--to", "neighborhood"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, result.output
    m = re.search(r"Run complete:\s*(\S+)", result.output)
    assert m, f"no run id in CLI output:\n{result.output}"
    return root, city, m.group(1)


def test_cli_run_matches_oracle(cli_run: tuple[Path, Path, str]) -> None:
    """Every stage output of the CLI-launched run matches the frozen A5 oracle."""
    _root, city, run_id = cli_run
    oracle = _oracle_dir()
    assert oracle is not None
    reports = ValidationService(city).validate_run(oracle, run_id=run_id)

    compared = [p for p in reports if p.report is not None]
    assert compared, "no stage parities were compared"
    failures = [p for p in compared if not p.report.passed]
    for p in failures:
        p.report.print()
    assert not failures, "CLI run parity failures vs oracle: " + ", ".join(
        f"{p.rel} ({p.report.rows_differing} differing)" for p in failures
    )


def test_web_map_layer_on_cli_run(cli_run: tuple[Path, Path, str]) -> None:
    """The run-scoped GeoJSON map layer builds off the completed run (results/map gate)."""
    root, _city, run_id = cli_run
    app = create_app(project_root=root)
    with TestClient(app) as client:
        resp = client.get(f"/api/cities/aspen-colorado/runs/{run_id}/geojson/ways")
        assert resp.status_code == 200, resp.text
        fc = resp.json()
        assert fc["type"] == "FeatureCollection"
        assert len(fc["features"]) > 0


def test_export_bundle_from_cli_run(cli_run: tuple[Path, Path, str], tmp_path: Path) -> None:
    """The app export orchestration writes a BNA bundle off the stored run."""
    import bikescore.stages  # noqa: F401 — register export targets
    from bikescore.export import _write_target

    from bikescore_app.bna.export_context import _EXPORT_TARGETS, build_export_context

    _root, city, run_id = cli_run
    ctx = build_export_context(city, run_id)
    dest = tmp_path / "export"
    dest.mkdir()
    written = _write_target(_EXPORT_TARGETS["stress"], ctx, dest, ["geojson"])
    assert written and written[0].exists()


# ── Web launch (prepare/execute) — cheap, proves the async path ───────────────


def test_web_run_launch_prepare_execute(tmp_path: Path) -> None:
    """POST /run then poll to completion for a cheap ``--until parse`` window."""
    root = tmp_path / "root"
    _scaffold(root)
    app = create_app(project_root=root)
    with TestClient(app) as client:
        start = client.post(
            "/api/cities/aspen-colorado/run",
            json={"until_stage": "parse"},
        )
        assert start.status_code == 200, start.text
        run_id = start.json()["run_id"]

        deadline = time.time() + 120
        status = None
        while time.time() < deadline:
            r = client.get(f"/api/cities/aspen-colorado/runs/{run_id}")
            assert r.status_code == 200
            status = r.json()["status"]
            if status in ("complete", "completed", "failed"):
                break
            time.sleep(0.5)
        assert status in ("complete", "completed"), f"web run did not complete: {status}"

        stages = client.get(f"/api/cities/aspen-colorado/runs/{run_id}/stages")
        assert stages.status_code == 200
        assert any(s["stage_name"] == "parse" for s in stages.json())
