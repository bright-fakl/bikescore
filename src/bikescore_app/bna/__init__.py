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

__all__ = ["BIKESCORE", "active_algorithm"]
