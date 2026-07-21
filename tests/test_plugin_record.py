"""The plugin record wires the core into the engine without naming a concrete config.

Two things are asserted:

1. **B2 gate — the engine names no concrete config type.** Grep the domain-free
   ``engine/`` tree for ``BNAConfig``: it must be absent. The engine may reference only
   generic contract types (``StageSpec``, ``InputProvider``) and an opaque config.

2. The single algorithm (plugin #1) is wired from the released ``bikescore`` core: its
   ``pipeline`` is core ``PIPELINE``, and its hooks are the core factories/providers.
"""

from __future__ import annotations

from pathlib import Path

from bikescore import PIPELINE, InputProvider, build_config
from bikescore.config import config_slice_for_stage

from bikescore_app.bna import BIKESCORE, active_algorithm
from bikescore_app.engine import Algorithm

_ENGINE = Path(__file__).resolve().parent.parent / "src" / "bikescore_app" / "engine"


def test_engine_does_not_name_bnaconfig() -> None:
    """B2 gate: the domain-free engine must never name the concrete BNAConfig type."""
    offenders = [
        str(p)
        for p in _ENGINE.rglob("*.py")
        if "__pycache__" not in p.parts and "BNAConfig" in p.read_text()
    ]
    assert not offenders, (
        "bikescore_app.engine must stay domain-free — 'BNAConfig' found in: " f"{offenders}"
    )


def test_bikescore_algorithm_is_wired() -> None:
    """Plugin #1 binds the released core's public contract surface."""
    assert isinstance(BIKESCORE, Algorithm)
    assert active_algorithm() is BIKESCORE
    assert BIKESCORE.pipeline is PIPELINE
    assert BIKESCORE.build_config is build_config
    assert BIKESCORE.slice_config is config_slice_for_stage
    assert isinstance(BIKESCORE.input_provider, InputProvider)
