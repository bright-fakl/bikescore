"""The domain-free orchestration substrate.

Everything here is a generic "cached DAG-of-file-stages runner" (index §8): run store,
DAG traversal, content-addressed hashing, planner, and run/results serving. It makes
**zero domain assumptions** — nothing about bikes, OSM, or scoring — and a small fixed
set of execution-model assumptions (files-through-directories, determinism, a static
declared DAG, named external inputs, a hashable opaque config, an author-declared
version).

The engine consumes exactly three things from any algorithm: the ``StageSpec`` contract
(from the core library), an **opaque** config object, and the injected
:class:`~bikescore_app.engine.plugin.Algorithm` plugin record. It must never name a
concrete config type — that is what keeps BNA "plugin #1" rather than a
hardwired assumption, and keeps this package extractable as ``bikescore-runner`` later.

**Boundary rule:** ``engine`` must not import ``bikescore_app.bna``. A CI guard enforces
it (``tests/test_import_guard.py``).
"""

from bikescore_app.engine.dag import (
    DAGCycleError,
    DAGUnknownDependencyError,
    ancestors,
    build_dag,
    descendants,
    stage_map,
    topological_order,
)
from bikescore_app.engine.engine import (
    DuplicateRunNameError,
    MissingDatasetInputError,
    NoStagesComputeError,
    PipelineEngine,
    RunExecutionError,
    RunPlanState,
    RunResult,
)
from bikescore_app.engine.planner import StagePlan, UpstreamNotCachedError, plan_run
from bikescore_app.engine.plugin import Algorithm

__all__ = [
    "Algorithm",
    "DAGCycleError",
    "DAGUnknownDependencyError",
    "DuplicateRunNameError",
    "MissingDatasetInputError",
    "NoStagesComputeError",
    "PipelineEngine",
    "RunExecutionError",
    "RunPlanState",
    "RunResult",
    "StagePlan",
    "UpstreamNotCachedError",
    "ancestors",
    "build_dag",
    "descendants",
    "plan_run",
    "stage_map",
    "topological_order",
]
