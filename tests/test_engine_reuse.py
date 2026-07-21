"""Content-addressed reuse semantics — the B3 gate, exercised on a synthetic algorithm.

These are the engine's *system-of-record* behaviours, independent of BNA: a re-run
reuses cached stages, a ``version`` bump recomputes that stage and cascades to its
descendants, and a config-slice change recomputes only the affected stages. A tiny
three-stage toy ``Algorithm`` (``a -> b -> c``) lets us assert them precisely and fast,
without the Aspen dataset — the Aspen end-to-end reproduction is
``test_engine_parity.py``.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from pathlib import Path

import pytest
from bikescore import StageSpec

from bikescore_app.engine import (
    NoStagesComputeError,
    PipelineEngine,
    RunResult,
)
from bikescore_app.engine.db import get_connection
from bikescore_app.engine.plugin import Algorithm

# ── A synthetic three-stage algorithm ────────────────────────────────────────────


def _make_run(tag: str) -> Callable[[dict[str, Path], Path, object], None]:
    """A deterministic stage body: write ``<name>.txt`` echoing config + upstream."""

    def _run(input_paths: dict[str, Path], output_dir: Path, config: object) -> None:
        assert isinstance(config, dict)
        parts = [f"{tag}:{config.get(tag)}"]
        for key, path in sorted(input_paths.items()):
            if key.startswith("dataset:"):
                parts.append(f"{key}={Path(path).read_text().strip()}")
            else:
                parts.append(f"{key}={(Path(path) / f'{key}.txt').read_text().strip()}")
        (output_dir / f"{tag}.txt").write_text("|".join(parts))

    return _run


def _algorithm(*, b_version: str = "1") -> Algorithm:
    stage_a = StageSpec("a", (), ("raw",), "1", _make_run("a"))
    stage_b = StageSpec("b", ("a",), (), b_version, _make_run("b"))
    stage_c = StageSpec("c", ("b",), (), "1", _make_run("c"))
    return Algorithm(
        pipeline=[stage_a, stage_b, stage_c],
        build_config=lambda *a, **k: {"a": 1, "b": 2, "c": 3},
        slice_config=lambda cfg, name: {"v": cfg[name]},
        input_provider=object(),  # unused: the engine never acquires
    )


@pytest.fixture
def dataset(tmp_path: Path) -> dict[str, Path]:
    raw = tmp_path / "raw.txt"
    raw.write_text("RAW")
    return {"raw": raw}


def _computed_here(engine: PipelineEngine, run_id: str) -> set[str]:
    conn = get_connection(engine.db_path)
    try:
        rows = conn.execute(
            "SELECT stage_name FROM run_stages WHERE run_id=? AND computed_here=1",
            (run_id,),
        ).fetchall()
    finally:
        conn.close()
    return {r["stage_name"] for r in rows}


# ── Tests ─────────────────────────────────────────────────────────────────────


def test_first_run_computes_all(tmp_path: Path, dataset: dict[str, Path]) -> None:
    engine = PipelineEngine(tmp_path / "ws", _algorithm())
    result: RunResult = engine.run(
        {"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy"
    )
    assert _computed_here(engine, result.run_id) == {"a", "b", "c"}
    # Outputs land under the content-addressed layout and are readable.
    assert (result.stage_dirs["c"] / "c.txt").exists()


def test_rerun_reuses_everything(tmp_path: Path, dataset: dict[str, Path]) -> None:
    engine = PipelineEngine(tmp_path / "ws", _algorithm())
    engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    # An identical second full run has nothing to compute.
    with pytest.raises(NoStagesComputeError):
        engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")


def test_version_bump_recomputes_and_cascades(
    tmp_path: Path, dataset: dict[str, Path]
) -> None:
    ws = tmp_path / "ws"
    PipelineEngine(ws, _algorithm(b_version="1")).run(
        {"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy"
    )
    # Bumping b's version invalidates b (new hash) and cascades to its descendant c;
    # a is untouched and reused.
    engine2 = PipelineEngine(ws, _algorithm(b_version="2"))
    result = engine2.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    assert _computed_here(engine2, result.run_id) == {"b", "c"}


def test_config_slice_change_recomputes_only_affected(
    tmp_path: Path, dataset: dict[str, Path]
) -> None:
    ws = tmp_path / "ws"
    engine = PipelineEngine(ws, _algorithm())
    engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    # Only c's slice changes ({"v": cfg["c"]}), so only c recomputes; a and b reuse.
    result = engine.run({"a": 1, "b": 2, "c": 99}, dataset, city_slug="toy")
    assert _computed_here(engine, result.run_id) == {"c"}


def test_partial_window_reuses_ancestors(
    tmp_path: Path, dataset: dict[str, Path]
) -> None:
    ws = tmp_path / "ws"
    engine = PipelineEngine(ws, _algorithm())
    engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    # A `--from b` window over an unchanged config: a is an out-of-window ancestor
    # resolved from the cache; b and c are eligible but content-unchanged, so the run
    # completes with nothing recomputed (no NoStagesComputeError for a windowed run).
    result = engine.run(
        {"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy", from_stage="b"
    )
    assert _computed_here(engine, result.run_id) == set()
    # But the reused stage matrix is still complete: b and c are recorded as reused.
    conn = get_connection(engine.db_path)
    try:
        names = {
            r["stage_name"]
            for r in conn.execute(
                "SELECT stage_name FROM run_stages WHERE run_id=?", (result.run_id,)
            ).fetchall()
        }
    finally:
        conn.close()
    assert names == {"a", "b", "c"}


def test_not_cacheable_stage_always_recomputes(
    tmp_path: Path, dataset: dict[str, Path]
) -> None:
    ws = tmp_path / "ws"
    algo = _algorithm()
    # Mark b non-cacheable: it must recompute every run even when content is unchanged.
    algo = dataclasses.replace(
        algo,
        pipeline=[
            dataclasses.replace(s, cacheable=False) if s.name == "b" else s
            for s in algo.pipeline
        ],
    )
    engine = PipelineEngine(ws, algo)
    engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    # b always recomputes; c cascades off b's recompute; a reuses.
    result = engine.run({"a": 1, "b": 2, "c": 3}, dataset, city_slug="toy")
    assert _computed_here(engine, result.run_id) == {"b", "c"}
