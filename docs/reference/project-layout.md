# Project layout

## Repository

```
bikescore-app/
  pyproject.toml            ← deps (bikescore + fastapi/uvicorn), the `bikescore` CLI entry point
  src/bikescore_app/
    engine/                 ← domain-free orchestration substrate (must NOT import bna/)
      plugin.py             ← Algorithm record (pipeline, build_config, slice_config, input_provider)
      dag.py                ← DAG over core's PIPELINE: stage_map, topological_order, ancestors/descendants
      hashing.py            ← content-addressed stage/dataset hashing
      planner.py            ← compute/reuse plan over a run window
      engine.py             ← PipelineEngine: prepare_run / execute_run / run
      db.py, models.py      ← run store schema + RunManifest/RunStage/ComputedStage
    bna/                    ← the BNA plugin's app-side
      algorithm.py          ← registers BIKESCORE as plugin #1
      services/             ← run / stage / dataset / acquire / maintenance / validation
      scenarios.py          ← scenario management (save/apply/delete/gc)
      config_resolver.py    ← workspace layering, provenance, serialize_complete_config
      city_config.py        ← city bikescore.yaml overrides + active dataset
      export_context.py     ← run-store → core ExportContext (map/export orchestration)
      decision_analysis.py  ← seam over core's DSL analysis (degrades if core lacks it)
      pipeline_registry.py  ← binds core PIPELINE to the active algorithm (stage_registry/version)
      settings.py, project.py, city_init.py, templates/, state_speeds.py
      web/                  ← FastAPI backend + built React frontend (static/)
      cli/                  ← the 13-group Typer CLI
  webui/                    ← React/TypeScript frontend source (built into bna/web/static/)
  tests/
  docs/, mkdocs.yml
```

## A city project on disk

```
{project_root}/{slug}/
  city.toml                 ← identity (name, region, FIPS)
  bikescore.yaml            ← the city's config overrides + applied scenario stack
  .bikescore/metadata.db    ← run store + dataset store (one SQLite file)
  datasets/                 ← acquired raw inputs (osm, boundary, census, lodes)
  outputs/{stage}/…         ← content-addressed stage output directories
  runs/{run_id}.log         ← per-run execution log
```

The `engine/` ↔ `bna/` split is enforced by a CI import guard
(`tests/test_import_guard.py`): the engine is a substrate that knows only `StageSpec` and the
plugin record, so a second scoring algorithm is a *move, not a refactor*.
