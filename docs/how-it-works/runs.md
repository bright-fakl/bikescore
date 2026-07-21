# Content-addressed runs

A **run** is one execution of the scoring pipeline recorded in a workspace's run store.
The core library (`bikescore`) can score a city with no database at all — `score_city`
walks the static `PIPELINE` into a temp directory and returns the outputs. The app adds
what an *orchestration* layer is for: a system of record. Every run is planned, hashed,
persisted, and — where the inputs and config are unchanged — **reused** instead of
recomputed.

The engine that does this (`bikescore_app.engine.PipelineEngine`) is **domain-free**. It
knows nothing about bikes, OSM, or scoring; it orchestrates a *cached DAG of
file-producing stages*. Everything BNA-specific reaches it through one injected
[plugin record](../reference/api.md) — the `Algorithm`
`{pipeline, build_config, slice_config, input_provider}`.

## What a run does

```python
from pathlib import Path

from bikescore import build_config, discover_inputs
from bikescore_app.bna import BIKESCORE
from bikescore_app.engine import PipelineEngine

engine = PipelineEngine(Path("workspace/aspen-colorado"), BIKESCORE)
result = engine.run(
    config=build_config("default"),
    dataset_paths=discover_inputs("datasets/aspen-colorado"),
    city_slug="aspen-colorado",
)
# result.run_id       -> the ULID recorded in the run store
# result.stage_dirs   -> {stage_name: output directory} for every stage in the run
```

`PipelineEngine.run` is `score_city` **plus** a system of record: SQLite recording,
content-addressed hashing, and cross-run reuse. It reuses the *same* core `run_stage`
primitive `score_city` uses to assemble each stage's inputs and invoke it — the app
never re-implements input-path assembly, so the two execution paths cannot drift. A full
app run therefore reproduces `score_city`'s output byte-for-byte (the parity gate proves
this against the frozen Aspen oracle).

## Planning: the active DAG

Core keeps a static ordered `PIPELINE`; it needs only *ordering*, not a runtime graph.
The app rebuilds a `{name: StageSpec}` lookup from that pipeline and **re-derives the DAG
from the same `depends_on` metadata** — one source of truth for dependencies, no
second hand-maintained edge list.

`prepare_run` computes the run's *active* set:

1. The **window** — the `--from` / `--to` stages requested (all of `PIPELINE` by
   default), plus everything in between.
2. Its full **ancestor closure** — every upstream stage the window transitively depends
   on.

Stages inside the window may compute; ancestors outside it must be **reused from the
content store** (a cache miss there raises `UpstreamNotCachedError` — you have to run the
upstream first). Either way the run records a *complete* stage matrix: every stage it
depended on, whether computed here or reused.

## Hashing and reuse

For each stage the planner computes an **expected hash** and consults the
`computed_stages` cache. If a row with that hash exists **and** its output directory is
still on disk, the stage is reused; otherwise it computes. The hash is a deterministic
function of four things — see [Caching & reuse](../reference/caching.md) for the exact
formula:

- the stage **name** and author-declared **version**,
- the **hashes of its upstream** stage outputs,
- the **content hashes of its dataset inputs**, and
- its **config-slice** — only the config fields that stage reads, via the plugin's
  `slice_config` hook.

The consequences fall out of the formula:

- **Re-running an unchanged run reuses everything.** A full run where nothing changed has
  nothing to compute and raises `NoStagesComputeError` (change the config, or target a
  stage with `--from`/`--to`, to force a distinct run).
- **A config change recomputes only the stages that read it.** Editing a stress
  threshold changes the `stress` config-slice, so `stress` and its descendants recompute;
  `parse`/`census`/`attributes` reuse their cached outputs.
- **A new dataset invalidates downstream automatically.** A different OSM file has a
  different content hash, so every stage that consumes it recomputes.
- **A `version` bump busts one stage's cache.** Bumping a stage's `version` (the author's
  cache-buster for a behavioural change) changes its hash; that stage recomputes and its
  descendants cascade.

A stage marked `cacheable=False` always recomputes (for nondeterministic or foreign
computation); the run still proceeds and downstream stays content-addressed on that
stage's *actual* output hash.

## Partial runs: `--from` / `--to` windows

```python
# Recompute stress and everything downstream of it; reuse parse..attributes from cache.
engine.run(config, dataset_paths, city_slug="aspen-colorado", from_stage="stress")

# Run only up to and including the graph stage.
engine.run(config, dataset_paths, city_slug="aspen-colorado", to_stage="graph")
```

`--from` includes a stage and all its descendants; `--to` stops after a stage (its
ancestors only). A windowed run does **not** error when everything is already cached —
you deliberately targeted specific stages, so it proceeds regardless.

## The run store

Runs are recorded in `<workspace>/.bikescore/metadata.db` (SQLite), across three tables:

| Table | One row per | Holds |
|---|---|---|
| `computed_stages` | unique `stage_hash` | the content-addressed cache — stage name/version, config-slice, input hashes, and the **output directory** that hash's files live in |
| `run_manifests` | run | status (`pending`->`running`->`complete`/`failed`), effective-config snapshot, lifecycle timestamps |
| `run_stages` | (run, stage) | which `stage_hash` the run used for that stage, and whether the run **computed it here** (`1`) or **reused** a prior one (`0`) |

Because `computed_stages` is keyed by hash, two runs that produce the same stage output
share one cache row and one directory — reuse is automatic and cross-run. Dataset
management (naming, versioning, provenance) is **not** the run store's concern; that is
the app's dataset service.

## Output layout

Computed stage outputs are written under the workspace, content-addressed:

```
<workspace>/
  .bikescore/metadata.db          <- the run store
  outputs/
    <stage>/<stage_hash>/         <- that stage's output files (parquet, etc.)
```

The directory is keyed purely on the stage hash — no timestamp — so identical
computations resolve to the same directory and the cache dedups naturally.
