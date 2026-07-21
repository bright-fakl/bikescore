# bikescore-app

**bikescore-app** is the orchestration layer around the
[`bikescore`](https://github.com/bright-fakl/bikescore) scoring core. Where the core scores
*one city, once, from files in memory*, the app manages **many cities over time**: a
workspace on disk, a content-addressed run store, dataset versioning, a REST API, a built
React web UI, and the full command-line interface.

The split is deliberate (bna-core Phase 38, index §2): the algorithm lives in `bikescore` with
no database, no workspace, and no web dependencies; everything about *running it repeatedly and
serving the results* lives here. The app depends on the core, never the reverse.

## What it adds over the core

| Concern | Core (`bikescore`) | App (`bikescore-app`) |
|---|---|---|
| Compute one city | `score_city(inputs, config)` | drives it through the run store |
| Config | `build_config(scenario)` | workspace layering + scenario management + provenance |
| Repeat runs | — | content-addressed cache: unchanged stages are reused |
| Many cities | — | a project workspace, one `metadata.db` per city |
| Datasets | file paths | versioned `Dataset`/`DataFile` records, acquire provider |
| Interfaces | minimal `bikescore-score` CLI | the 13-group `bikescore` CLI + FastAPI + React UI |

## Architecture at a glance

```
bikescore-app/
  engine/   ← domain-free substrate: run store, DAG, hashing, planner (knows only StageSpec)
  bna/      ← the BNA plugin's app-side: services, scenario mgmt, config workspace, web, CLI
```

`engine/` never imports `bna/` (CI-guarded). This keeps a future third scoring algorithm a
*move, not a refactor*: it would plug into the same engine via the plugin record.

Start with [Installation](installation.md), then the [Web UI walkthrough](tutorial/web-ui-walkthrough.md)
or the [CLI reference](reference/cli.md).
