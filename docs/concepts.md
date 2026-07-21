# Concepts

A quick tour of the orchestration vocabulary. The *algorithm* concepts (stress, connectivity,
scoring) live in the [core docs](https://github.com/bright-fakl/bikescore); this page covers
what the app adds.

## Project workspace

A **project** (or **city**) is a directory on disk holding one city's identity
(`city.toml`), its config overrides (`bikescore.yaml`), a run store, and computed stage
outputs. Multiple projects live side by side under the **project root**. Each project owns a
single SQLite `metadata.db` holding both the run store and the dataset store.

## Datasets

A **dataset** is a versioned bundle of the raw inputs a run consumes (OSM PBF, boundary,
census, LODES). The `AcquireService` wraps the core `acquire_city` (download) and registers
the result as a `Dataset` with per-file `DataFile` records (content hashes, vintage). Runs
link to the dataset they used via `run_datasets`.

## Runs and content-addressed reuse

A **run** executes the pipeline and records a complete **stage matrix**: which
`stage_hash` each stage used and whether the run **computed it here** or **reused** a prior
result. A stage's hash is derived from its config slice, its `STAGE_VERSION`, and its input
hashes — so re-running with an unchanged config **reuses** every unaffected stage and only
recomputes what actually changed. There is no "base run"; reuse is automatic and
content-addressed. See [Content-addressed runs](how-it-works/runs.md).

## Scenarios and config layering

A **scenario** is a reusable, named config delta (rules, thresholds, destination catalogs,
attributes). The app resolves a city's **effective config** by layering: the `default`
foundation → the city's applied scenario stack → the city's scalar overrides → any per-run
`--set`. The scenario *library* (create/apply/delete/gc) is app-owned; the core only knows
how to turn a resolved scenario document into a `BNAConfig` (`build_config`).

## The engine / plugin boundary

The **engine** is a domain-free "cached DAG-of-file-stages runner". It consumes the core's
`StageSpec` metadata and an opaque config through a **plugin record** (`Algorithm =
{pipeline, build_config, slice_config, input_provider}`) — it never names `BNAConfig`. The
BNA algorithm is registered as plugin #1. This is what keeps the substrate reusable.
