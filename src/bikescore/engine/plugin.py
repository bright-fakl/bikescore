"""The plugin record — the domain-free contract between the engine and an algorithm.

The engine orchestrates a *cached DAG of file-producing stages* and makes zero domain
assumptions (index §8). Everything it needs from a specific algorithm arrives through
one injected record, :class:`Algorithm`, so the engine never imports or names a concrete
config type. BNA is registered as plugin #1 in
:mod:`bikescore.bna.algorithm`; a second scoring library would plug in here at
~no extra cost by supplying its own ``Algorithm``.

The only core types this module references are the *generic* contract types
``StageSpec`` and ``InputProvider`` — both algorithm-agnostic ports, not BNA specifics.
The config the engine hashes and passes to stages is deliberately typed ``object`` /
``Any`` (opaque): the engine serializes it and slices it through the injected hooks
without knowing its shape.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bikescore_bna import InputProvider, StageSpec


@dataclass(frozen=True)
class Algorithm:
    """A scoring algorithm as the engine sees it — a domain-free plugin record.

    The engine type-checks against this record plus ``StageSpec`` and an *opaque*
    config only. It never names the concrete config type; ``build_config`` returns one
    and ``slice_config`` accepts one, both typed as ``object`` from the engine's side.

    Attributes:
        pipeline: The algorithm's ordered stages (core ``PIPELINE``). The engine
            rebuilds its ``{name: StageSpec}`` lookup and re-derives the DAG from each
            stage's ``depends_on`` — one source of truth for the graph shape.
        build_config: Factory turning a scenario selector (+ overrides) into the opaque
            config object (core ``build_config``). The engine treats the result as
            opaque and hands it back to stages unmodified.
        slice_config: Fine-grained cache-invalidation hook mapping ``(config, stage
            name) -> serializable slice`` (core ``config_slice_for_stage``). An
            *optimization*: without it the engine could hash the whole config per stage
            (coarser but still correct). See index §8-E.
        input_provider: Produces the named external ``dataset_inputs`` a run consumes
            (core ``InputProvider``; US census/LODES is the default). The engine treats
            the dataset names as opaque — the provider is what gives them meaning.
    """

    pipeline: list[StageSpec]
    build_config: Callable[..., object]
    slice_config: Callable[..., Any]
    input_provider: InputProvider
