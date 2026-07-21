"""The BNA shell — the app-side of the `bikescore` plugin.

This layer is BNA-specific by design: it registers the concrete `bikescore` algorithm
as the engine's plugin #1, and (across later phases) hosts the rule/config/catalog
editor backends, the OSM/census/LODES acquire provider wiring, scenario management, and
config-workspace layering. It is "the plugin's app-side," not generic orchestrator code.

It may import both the ``bikescore`` core and ``bikescore_app.engine``. The reverse —
``engine`` importing ``bna`` — is forbidden (CI-guarded), which is what keeps the engine
a domain-free substrate.
"""

from bikescore_app.bna.algorithm import BIKESCORE, active_algorithm
from bikescore_app.bna.config_resolver import (
    effective_stage_params,
    resolve_config,
    serialize_complete_config,
    sparse_config_diff,
)
from bikescore_app.bna.services import (
    AcquireService,
    DatasetService,
    MaintenanceService,
    RunService,
    StageService,
    ValidationService,
)

__all__ = [
    "BIKESCORE",
    "AcquireService",
    "DatasetService",
    "MaintenanceService",
    "RunService",
    "StageService",
    "ValidationService",
    "active_algorithm",
    "effective_stage_params",
    "resolve_config",
    "serialize_complete_config",
    "sparse_config_diff",
]
