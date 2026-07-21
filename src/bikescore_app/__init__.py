"""bikescore-app — orchestration for the `bikescore` scoring core.

This package turns the stateless, single-city `bikescore` library into a system of
record: a multi-city workspace, content-addressed runs with reuse, dataset versioning,
scenario management, a web UI, and the full CLI. `bikescore` computes; `bikescore_app`
remembers, caches, compares, and serves.

Two internal layers, with a load-bearing one-way boundary:

- ``bikescore_app.engine`` — a **domain-free** substrate: run store, DAG, hashing,
  planner, and generic run/results serving. It knows only the ``StageSpec`` contract,
  an opaque config, and the injected :class:`~bikescore_app.engine.plugin.Algorithm`
  record. It never names ``BNAConfig`` or anything BNA-specific, so a future
  ``bikescore-runner`` extraction is a *move, not a refactor*.
- ``bikescore_app.bna`` — the BNA shell: the concrete algorithm registration, the
  rule/config/catalog editor backends, the OSM/census/LODES acquire provider, scenario
  management, and config-workspace layering. This is "the plugin's app-side."

``engine`` must never import ``bna``. See phases/38* in the bna-core repo.
"""

__version__ = "0.1.0"
