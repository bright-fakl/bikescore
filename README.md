# bikescore

**Orchestration for [`bikescore-bna`](https://github.com/bright-fakl/bikescore-bna) — workspace, content-addressed runs, and the web UI.**

`bikescore` is a stateless, single-city scoring library: files in, scores out. `bikescore`
wraps it in a system of record so you can manage many cities, cache and reuse stage outputs,
version datasets and scenarios, compare runs, and drive the whole thing from a web UI or the
full CLI.

- **Multi-city workspace** — a project directory with cities, datasets, scenarios, and runs.
- **Content-addressed runs** — every stage output is hashed on its config-slice, upstream
  hashes, dataset hashes, and version; an unchanged re-run reuses cached outputs, a version
  bump recomputes. `--from`/`--to` windows run partial pipelines.
- **Dataset versioning** — acquired OSM/census/LODES inputs are registered, deduplicated, and
  tracked with provenance in a SQLite run store.
- **Scenario management** — save, apply, derive, and garbage-collect scenario configs on top of
  the core's bundled scenarios.
- **Web UI + full CLI** — launch runs, browse results and maps, and edit rules/config/catalogs
  against the core's *published* schema.

## Architecture

```
bikescore
├── bikescore/engine/   domain-free substrate: run store, DAG, hashing, planner,
│                           run/results serving — knows only StageSpec + an opaque config
│                           + the injected Algorithm plugin record (never names BNAConfig)
└── bikescore/bna/      the BNA shell: registers `bikescore` as plugin #1, plus the
                            acquire provider, scenario management, config workspace, and the
                            rule/config/catalog editor backends
```

The dependency direction is strict and one-way: **`bikescore` imports `bikescore`; the core
never imports the app.** Inside the app, **`engine` never imports `bna`** — the engine is a
generic "cached DAG-of-file-stages runner" with BNA as plugin #1, which keeps a future
`bikescore-runner` extraction a move rather than a refactor. Both boundaries are CI-guarded.

## Install (dev)

```
uv sync                 # pulls the editable `bikescore-bna` core from ../bikescore-bna
uv run pytest
```

## License

MIT
