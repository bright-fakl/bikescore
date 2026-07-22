"""BNA-shell bridge to the core pipeline's stage metadata.

The core library exposes its pipeline as an ordered ``PIPELINE`` list of :class:`StageSpec`
dataclasses (no import-time registry). The domain-free engine (`engine.dag`) turns any
``pipeline`` into a ``{name: StageSpec}`` map + topological order but never names the BNA
algorithm. This module is the BNA-side convenience that binds those to the active
``BIKESCORE`` algorithm, replacing bna-core's global ``get_registry()`` for the web/CLI
shell (which needs stage names, versions, and per-stage rule variables).
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

from bikescore_bna.stage import build_rule_variables

from bikescore.bna.algorithm import BIKESCORE
from bikescore.engine.dag import stage_map, topological_order

if TYPE_CHECKING:
    from bikescore_bna.config import BNAConfig
    from bikescore_bna.stage import StageSpec


def stage_registry() -> dict[str, StageSpec]:
    """Return the active algorithm's ``{stage_name: StageSpec}`` map."""
    return stage_map(BIKESCORE.pipeline)


def pipeline_order() -> list[str]:
    """Return the pipeline stage names in a valid topological order."""
    return topological_order(stage_registry())


def stage_rule_variables(stage_name: str, config: BNAConfig) -> dict[str, Any]:
    """Resolve the ``$var:`` rule variables a stage injects, from the core stage module.

    Returns an empty dict for stages that inject none. Best-effort: unknown stages or
    stages without a ``_RULE_VARIABLES`` table resolve to ``{}``.
    """
    try:
        module = importlib.import_module(f"bikescore_bna.stages.{stage_name}")
    except ModuleNotFoundError:
        return {}
    rule_variables = getattr(module, "_RULE_VARIABLES", None)
    if not rule_variables:
        return {}
    return build_rule_variables(rule_variables, config)
