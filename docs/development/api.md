# Internal API

This page sketches the internal Python surfaces the app is built from. For the *public*
service/web API, see [Service & web API](../reference/api.md).

## The engine substrate (`bikescore_app.engine`)

- **`Algorithm`** (`plugin.py`) — the domain-free plugin record:
  `{pipeline, build_config, slice_config, input_provider}`. The engine consumes only this and
  `StageSpec`; it never names `BNAConfig`.
- **`PipelineEngine`** (`engine.py`) — `prepare_run(config, dataset_paths, …) → (run_id,
  state)`, `execute_run(run_id, state, callbacks)`, and the combined `run(…)`. Writes the run
  manifest + stage matrix to the run store.
- **DAG** (`dag.py`) — `stage_map(pipeline)`, `topological_order`, `ancestors`,
  `descendants`, `build_dag`. Rebuilt from the core `PIPELINE`; the single source of stage
  dependencies.
- **hashing / planner** — content-address a stage from its config slice + `STAGE_VERSION` +
  input hashes; plan `compute` vs `reuse` over a run window.

## The BNA shell (`bikescore_app.bna`)

- **Services** — `RunService` (the run-prep chokepoint: resolve config → validate → resolve
  dataset → drive engine → record `run_datasets`), plus `Stage`, `Dataset`, `Acquire`,
  `Maintenance`, `Validation` services.
- **`pipeline_registry`** — binds the core `PIPELINE` to the active algorithm:
  `stage_registry()`, `pipeline_order()`, `stage_rule_variables()`.
- **`export_context`** — run-store → core `ExportContext` + calver output directories.
- **`decision_analysis`** — the single seam over core's DSL analysis (auto-upgrades when core
  ships it; otherwise degrades).

## Boundary rule

`engine/` must not import `bna/`. `tests/test_import_guard.py` enforces both this and the
cross-repo rule (the core must not import the app).
