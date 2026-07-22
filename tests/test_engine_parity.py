"""B3 headline gate — a full *app* run of Aspen reproduces the A5 core oracle.

The engine (run store + hashing + DAG reuse) wraps the same core ``run_stage`` primitive
``score_city`` uses, so a full ``PipelineEngine.run`` over the BNA algorithm must land
byte-for-byte on the frozen bna-core Aspen oracle that Part A validated. This drives the
whole ``parse -> … -> neighborhood`` pipeline through the *app* path (SQLite recording,
content-addressed output dirs) and compares every stage output to
``../bikescore-bna/tests/oracle/aspen/<stage>/`` with the shared ``bikescore_bna.parity`` harness
— the same one backing the core parity test — within ``KNOWN_DEVIATIONS``.

The Aspen **inputs** and the **oracle** both live outside this repo (frozen bna-core
workspace; gitignored core oracle), so the module ``skip``s when either is absent (cold
clone / CI). Point at them with ``BIKESCORE_ASPEN_DATASETS`` / ``BIKESCORE_ASPEN_ORACLE``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from bikescore_bna import ScoreResult, discover_inputs
from bikescore_bna.city import CityIdentity
from bikescore_bna.deviations import KNOWN_DEVIATIONS
from bikescore_bna.parity import STAGE_FILES, _discover_dest_cases, compare_stage
from bikescore_bna.state_speeds import resolve_city_speed_defaults

from bikescore.bna import BIKESCORE
from bikescore.engine import PipelineEngine

_DEFAULT_DATASETS = Path(
    "/home/fabian/Projects/RideScore/BNA/bna-core-projects/aspen-colorado/datasets"
)
_DEFAULT_ORACLE = Path(
    "/home/fabian/Projects/RideScore/BNA/bikescore-bna/tests/oracle/aspen"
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


_CASES: dict[str, tuple[str, str, object]] = (
    {**STAGE_FILES, **_discover_dest_cases(_oracle_dir())} if _oracle_dir() else {}
)


pytestmark = [
    pytest.mark.integration,
    pytest.mark.slow,
    pytest.mark.skipif(
        _aspen_inputs() is None or _oracle_dir() is None,
        reason="Aspen inputs/oracle absent — set BIKESCORE_ASPEN_DATASETS / _ORACLE",
    ),
]


@pytest.fixture(scope="module")
def engine_result(tmp_path_factory: pytest.TempPathFactory) -> ScoreResult:
    """Run the whole pipeline through the app engine; expose it as a core ScoreResult.

    Wrapping the engine's ``stage_dirs`` in a core ``ScoreResult`` lets the parity
    harness compare the *app* run exactly as it compares a ``score_city`` run — proving
    the two execution paths agree.
    """
    inputs = _aspen_inputs()
    assert inputs is not None  # guarded by pytestmark
    workspace = tmp_path_factory.mktemp("aspen-ws")
    engine = PipelineEngine(workspace, BIKESCORE)
    config = BIKESCORE.build_config("default")
    # Mirror the real shell: both score_city (core CLI) and the app RunService resolve
    # FIPS-derived locale speed defaults onto the config before running (design 6545138 —
    # "core owns speed defaults; shell forwards CityIdentity only"). The raw engine does
    # not, so the fixture must, or Aspen's residential default (20) never lands.
    resolve_city_speed_defaults(
        config,
        CityIdentity(
            name="Aspen", slug="aspen-colorado", region="Colorado",
            country="united states", fips_code="0803620",
        ),
    )
    result = engine.run(
        config, inputs, city_slug="aspen-colorado", to_stage="neighborhood"
    )
    return ScoreResult(stage_dirs=result.stage_dirs, workdir=workspace)


def test_run_reproduces_a5_oracle_completely(engine_result: ScoreResult) -> None:
    """Every stage the run produced must exist — all 11 pipeline stage dirs present."""
    assert set(engine_result.stage_dirs) >= {
        "parse", "census", "jobs", "attributes", "segment", "stress",
        "graph", "connectivity", "destinations", "scores", "neighborhood",
    }


@pytest.mark.parametrize("case", list(_CASES), ids=list(_CASES))
def test_stage_matches_oracle(case: str, engine_result: ScoreResult) -> None:
    rel, stage, key = _CASES[case]
    oracle = _oracle_dir()
    assert oracle is not None
    parity = compare_stage(
        engine_result, oracle, case, rel, stage, key,
        city="aspen-colorado", deviations=KNOWN_DEVIATIONS,
    )
    if parity.skip_reason is not None:
        pytest.skip(parity.skip_reason)
    assert parity.report is not None
    if not parity.report.passed:
        parity.report.print()
    assert parity.report.passed, (
        f"{rel}: {parity.report.rows_differing} differing rows, "
        f"{parity.report.rows_only_computed} only-computed, "
        f"{parity.report.rows_only_reference} only-reference"
    )
