# CLI

The `bikescore` command is the full orchestration CLI. (The core library ships a separate,
minimal `bikescore-score` single-city CLI.) Run `bikescore --help` for the grouped command
list; every group takes `--city <slug>` or infers the city from a `city.toml` in the current
directory or a parent.

## Command groups

| Group | Panel | What it does |
|---|---|---|
| `city` | Basic | Create / configure / list cities. |
| `run` | Basic | Launch and manage pipeline runs. |
| `scenario` | Basic | Manage the global scenario library. |
| `dataset` | Advanced | Acquire and manage versioned source datasets. |
| `export` | Advanced | Export run outputs to GeoJSON / Shapefile / CSV. |
| `osm` | Advanced | Manage the shared OSM download cache. |
| `rules` | Advanced | Inspect and (where core supports it) analyze stress/classification rule sets. |
| `stage` | Advanced | Inspect computed stage metadata. |
| `validate` | Advanced | Validate stage output against reference parquets. |
| `attributes` | Advanced | Inspect computed-column attributes. |
| `destinations` | Advanced | Inspect destination catalogs and the effective registry. |
| `settings` | System | Get/set global settings (project root, PBF cache). |
| `web` / `api` | Basic/Advanced | Start the web UI / API server. |
| `version`, `verify`, `trace`, `gc`, `integrity`, `migrate` | — | Maintenance commands. |

## Launching a run

```bash
# Full pipeline for the active dataset; cached stages are reused automatically.
bikescore run new --city aspen-colorado

# Windowed run + one-off overrides; copy another run's selection with --like.
bikescore run new --city aspen-colorado --to stress --set connectivity.n_workers=4
bikescore run new --city aspen-colorado --scenario high-stress-tolerance --like 01KY…
```

`run new` is the CLI's entry into the app's run-prep chokepoint (`RunService.run`): it
resolves the effective config from the scenario stack + `--set`, gates it through
`validate(runtime=True)`, resolves the active dataset to `{role: path}`, and drives the
content-addressed engine. `run resume <id>` re-runs a prior run's recorded selection —
completed stages are reused by content hash, so only the incomplete tail recomputes.

## Exporting

```bash
bikescore export bundle bna --city aspen-colorado --to exports/   # calver-versioned dir
bikescore export target neighborhood_census_blocks --format geojson --city aspen-colorado
```

Export resolves a stored run's stage outputs into a core `ExportContext` and runs the core
export targets over them (see [Web UI](web-ui.md) for the equivalent map layers).
