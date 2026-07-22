"""Register `bikescore-bna` as the engine's algorithm (plugin #1).

This is the one place the concrete `bikescore-bna` core is bound into an
:class:`~bikescore.engine.plugin.Algorithm` record. The engine consumes the record
without ever naming ``BNAConfig`` — the config type flows through ``build_config`` /
``slice_config`` as an opaque object. A second scoring library would add its own module
like this one and its own ``Algorithm``; the global stage-name registry means one active
algorithm per workspace/process for now (index §9.1), so this module exposes a single
active algorithm.

The core symbols bound here are all *public* contract surfaces:
- ``PIPELINE`` — the ordered ``list[StageSpec]`` (core ``__all__``).
- ``build_config`` — scenario/overrides -> config (core ``__all__``).
- ``config_slice_for_stage`` — per-stage config slice for fine-grained cache
  invalidation (``bikescore_bna.config``).
- ``UsCensusLodesProvider`` — the default US ``InputProvider`` (``bikescore_bna.acquire``).
  The app injects ``pbf_cache_dir`` / dataset-registration around it in later phases;
  the bare provider is the plugin's default input seam.
"""

from __future__ import annotations

from bikescore_bna import PIPELINE, build_config
from bikescore_bna.acquire import UsCensusLodesProvider
from bikescore_bna.config import config_slice_for_stage

from bikescore.engine.plugin import Algorithm

# Plugin #1: the BNA scoring algorithm, bound to the released `bikescore-bna` core.
BIKESCORE = Algorithm(
    pipeline=PIPELINE,
    build_config=build_config,
    slice_config=config_slice_for_stage,
    input_provider=UsCensusLodesProvider(),
)

# One active algorithm per workspace/process (index §9.1). Keyed for a future
# namespaced multi-algorithm registry; today there is exactly one entry.
ALGORITHMS: dict[str, Algorithm] = {"bikescore-bna": BIKESCORE}


def active_algorithm() -> Algorithm:
    """Return the algorithm the engine orchestrates in this workspace/process."""
    return BIKESCORE
