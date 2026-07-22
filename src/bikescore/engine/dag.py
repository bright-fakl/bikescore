"""The dynamic DAG the core deliberately dropped (index §2.1).

Core ships a static ``PIPELINE`` list and a ~20-line ``score_city`` loop — it needs
only *ordering*, not a runtime graph. Orchestration needs more: reuse planning and
``--from/--to`` partial-run windows require the transitive ``ancestors`` / ``descendants``
of a stage. So the app rebuilds a ``{name: StageSpec}`` lookup from the algorithm's
``pipeline`` and **re-derives the graph from the same ``depends_on`` metadata** — one
source of truth for deps, no second hand-maintained edge list.

Everything here takes an explicit ``stages`` lookup (``{name: StageSpec}``); there is no
global registry and no import-side-effect registration — a clean break from bna-core's
mutable ``_REGISTRY``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from graphlib import CycleError as _CycleError
from graphlib import TopologicalSorter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bikescore_bna import StageSpec

StageMap = Mapping[str, "StageSpec"]


class DAGCycleError(RuntimeError): ...


class DAGUnknownDependencyError(RuntimeError): ...


def stage_map(pipeline: Sequence[StageSpec]) -> dict[str, StageSpec]:
    """Rebuild the ``{name: StageSpec}`` lookup from an algorithm's ordered pipeline."""
    return {stage.name: stage for stage in pipeline}


def _collect_with_ancestors(stages: StageMap, names: list[str]) -> set[str]:
    """Return names + all transitive ancestors. Raises on unknown stages."""
    included: set[str] = set()
    queue = list(names)
    while queue:
        name = queue.pop()
        if name in included:
            continue
        if name not in stages:
            raise DAGUnknownDependencyError(f"Stage '{name}' is not in the pipeline")
        included.add(name)
        queue.extend(stages[name].depends_on)
    return included


def build_dag(stages: StageMap, stage_names: list[str] | None = None) -> dict[str, set[str]]:
    """Build the dependency graph ``{name: {upstream, ...}}`` from ``depends_on`` metadata.

    Args:
        stages: The ``{name: StageSpec}`` lookup (see :func:`stage_map`).
        stage_names: If provided, restrict to these stages and their transitive ancestors.

    Raises:
        DAGCycleError: If a cycle is detected.
        DAGUnknownDependencyError: If a ``depends_on`` references an unknown stage.
    """
    if stage_names is not None:
        included = _collect_with_ancestors(stages, stage_names)
    else:
        for name, stage in stages.items():
            for dep in stage.depends_on:
                if dep not in stages:
                    raise DAGUnknownDependencyError(
                        f"Stage '{name}' depends on unknown stage '{dep}'"
                    )
        included = set(stages.keys())

    graph = {name: set(stages[name].depends_on) for name in included}

    try:
        TopologicalSorter(graph).prepare()
    except _CycleError as exc:
        raise DAGCycleError(f"Cycle detected in stage DAG: {exc}") from exc

    return graph


def topological_order(
    stages: StageMap,
    stage_names: list[str] | None = None,
    from_stage: str | None = None,
    to_stage: str | None = None,
) -> list[str]:
    """Return stage names in topological execution order.

    Args:
        stages: The ``{name: StageSpec}`` lookup.
        stage_names: If provided, restrict to these stages and their ancestors.
        from_stage: Include this stage and all descendants (recompute from here down).
        to_stage: Stop after this stage (include ancestors of ``to_stage`` only).
    """
    dag = build_dag(stages, stage_names)
    order = list(TopologicalSorter(dag).static_order())

    if to_stage is not None:
        to_set = {to_stage} | ancestors(stages, to_stage)
        order = [s for s in order if s in to_set]

    if from_stage is not None:
        from_set = {from_stage} | descendants(stages, from_stage)
        order = [s for s in order if s in from_set]

    return order


def ancestors(stages: StageMap, stage_name: str) -> set[str]:
    """All transitive upstream dependencies of ``stage_name`` (not including itself)."""
    visited: set[str] = set()
    queue = list(stages[stage_name].depends_on)
    while queue:
        dep = queue.pop()
        if dep in visited:
            continue
        visited.add(dep)
        queue.extend(stages[dep].depends_on)
    return visited


def descendants(stages: StageMap, stage_name: str) -> set[str]:
    """All transitive downstream stages depending on ``stage_name`` (not including itself)."""
    reverse: dict[str, set[str]] = {name: set() for name in stages}
    for name, stage in stages.items():
        for dep in stage.depends_on:
            if dep in reverse:
                reverse[dep].add(name)

    visited: set[str] = set()
    queue = list(reverse.get(stage_name, set()))
    while queue:
        s = queue.pop()
        if s in visited:
            continue
        visited.add(s)
        queue.extend(reverse.get(s, set()))
    return visited
