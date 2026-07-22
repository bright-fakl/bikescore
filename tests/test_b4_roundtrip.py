"""B4 headline gate — dataset **acquire -> run -> validate** round-trips to the A5 oracle.

Exercises the whole service layer end to end through the workspace path that Part B
adds on top of the engine:

1. ``AcquireService`` wraps core ``acquire_city`` (here via a stub provider that hands
   back the frozen Aspen inputs, since a live re-download can't byte-reproduce A5) and
   registers the result as a ``Dataset`` in the dataset store.
2. ``RunService.run`` resolves the effective config from the city's ``scenario: default``
   (the app-half ``config_resolver``), gates it through ``validate(runtime=True)``,
   resolves the active dataset to ``{role: path}``, drives the engine, and records the
   ``run_datasets`` link.
3. ``ValidationService.validate_run`` resolves the stored run's stage dirs and delegates
   to core ``bikescore_bna.parity`` — the *same* comparators the core test harness uses.

The Aspen inputs + oracle live outside this repo (frozen bna-core workspace; gitignored
core oracle), so the module ``skip``s when either is absent. Point at them with
``BIKESCORE_ASPEN_DATASETS`` / ``BIKESCORE_ASPEN_ORACLE``.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from bikescore_bna import discover_inputs

from bikescore.bna.city_config import CityConfig, save_city_config, set_active_dataset
from bikescore.bna.services import AcquireService, RunService, ValidationService

_DEFAULT_DATASETS = Path(
    "/home/fabian/Projects/RideScore/BNA/bna-core-projects/aspen-colorado/datasets"
)
_DEFAULT_ORACLE = Path("/home/fabian/Projects/RideScore/BNA/bikescore-bna/tests/oracle/aspen")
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

    def acquire(
        self, city: object, out_dir: Path, *, force: bool = False
    ) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for role, src in self._source.items():
            dest = Path(out_dir) / src.name
            shutil.copy2(src, dest)
            out[role] = dest
        return out


@pytest.fixture(scope="module")
def city_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A scaffolded Aspen workspace pointing at the ``default`` scenario."""
    root = tmp_path_factory.mktemp("aspen-workspace")
    city = root / "aspen-colorado"
    city.mkdir()
    (city / "city.toml").write_text(_CITY_TOML, encoding="utf-8")
    save_city_config(city, CityConfig(base="default"))
    return city


@pytest.fixture(scope="module")
def completed_run(city_dir: Path) -> tuple[Path, str]:
    """acquire -> run through the service layer; returns (city_dir, run_id)."""
    inputs = _aspen_inputs()
    assert inputs is not None  # guarded by pytestmark

    dataset = AcquireService(city_dir).acquire(provider=_StubProvider(inputs))
    assert len(dataset.files) == 5  # osm/boundary/census/lodes_main/lodes_aux
    set_active_dataset(city_dir, dataset.dataset_id)

    result = RunService(city_dir).run(to_stage="neighborhood")
    return city_dir, result.run_id


def test_run_produced_all_stage_dirs(completed_run: tuple[Path, str]) -> None:
    """The run recorded a complete stage matrix (all 11 pipeline stages)."""
    city, run_id = completed_run
    stage_dirs = ValidationService(city).resolve_run_stage_dirs(run_id)
    assert set(stage_dirs) >= {
        "parse", "census", "jobs", "attributes", "segment", "stress",
        "graph", "connectivity", "destinations", "scores", "neighborhood",
    }


def test_validate_run_matches_oracle(completed_run: tuple[Path, str]) -> None:
    """Every stage output of the stored run matches the frozen A5 oracle."""
    city, run_id = completed_run
    oracle = _oracle_dir()
    assert oracle is not None
    reports = ValidationService(city).validate_run(oracle, run_id=run_id)

    compared = [p for p in reports if p.report is not None]
    assert compared, "no stage parities were actually compared"
    failures = [p for p in compared if not p.report.passed]
    for p in failures:
        p.report.print()
    assert not failures, (
        "stage parity failures vs oracle: "
        + ", ".join(
            f"{p.rel} ({p.report.rows_differing} differing)" for p in failures
        )
    )
