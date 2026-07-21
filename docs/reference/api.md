# Service & web-backend API

`bikescore-app` exposes a **service layer** under `bikescore_app.bna.services` — thin,
stateless facades over one city's `metadata.db` (the run store + dataset store) and the
`engine` substrate, re-pointed onto the core `bikescore` algorithm via the plugin
record. The web-backend HTTP API (Phase 38k) wraps these same services.

Each service takes a `city_dir` (a workspace city directory) and opens its own SQLite
connection per call. Services may import `engine` and `bikescore`; the reverse is
forbidden.

## Run orchestration — `RunService`

`RunService` is the run-prep chokepoint: it resolves the effective config, validates it,
resolves the active dataset to `{role: path}`, drives the engine, and records the
`run_datasets` link.

```python
from bikescore_app.bna.services import RunService

svc = RunService(city_dir)                 # uses the active algorithm (bikescore)
result = svc.run(                          # acquire the dataset first (below)
    scenarios=None,                        # per-run --scenario (replaces city scenario)
    set_overrides=None,                    # per-run --set scalars
    dataset=None,                          # dataset id; None → city's active dataset
    to_stage="neighborhood",               # optional --from/--to window
)
result.run_id, result.stage_dirs           # RunResult
```

`run()` validates the resolved config (`validate(runtime=True)`, the Phase 35i gate)
**before** any dataset resolution or stage execution, so a bad config is rejected
without a dataset.

Query / lifecycle methods: `list_runs`, `get_run`, `get_run_stages`, `compare_runs`,
`stop_run`, `delete_run` (deletes exclusively-referenced stages only), `protect` /
`unprotect`, `tag`, and `plan_run` (a dry-run of the content-addressed planner).

## Datasets — `AcquireService` / `DatasetService`

`AcquireService.acquire` wraps core `acquire_city` (the DB-free downloader) and adds the
SQLite `DataFile` / `Dataset` registration that core deliberately omits:

```python
from bikescore_app.bna.services import AcquireService

dataset = AcquireService(city_dir).acquire(
    base_dataset=None,     # None → continue from the most recent dataset, else fresh
    force=False,
    provider=None,         # override the default US census/LODES InputProvider
)
```

Never pass the literal `"last"` as `base_dataset` — `None` is the safe "most recent or
fresh" form.

`DatasetService` is the store: file-level dedup (`register_file` on
`(role, content_hash)`), combination-level dedup (`find_or_create_dataset` on the exact
`{role: file_id}` set), `resolve_dataset_paths` (id → `{role: Path}`),
`resolve_dataset_ref` (id / name / `"last"`), plus `delete` / `protect` / `tag`.

## Stages — `StageService`

Read-only queries over the content-addressed cache: `list_stages`, `get_stage`,
`list_versions`, `get_stage_runs`, `get_upstream` / `get_downstream`.

## Maintenance — `MaintenanceService`

- `gc(dry_run=…)` — remove `computed_stages` rows not referenced by any run (never
  removes a stage any run still uses).
- `integrity_check(fix=…)` — cross-check run / stage / dataset references.
- `verify_stage(stage, run_id=…)` — recompute one cached stage from the same inputs via
  the engine's `run_stage` primitive and compare **semantically** (float-tolerant):
  a missing output is *restored*, a matching one is a *match*, a divergent one *differs*
  (never overwriting the cached output).

## Validation — `ValidationService`

Resolves a stored run's stage output directories and delegates to the core parity
comparators — see [Validation](../development/validation.md).

## Scenario management

`bikescore_app.bna.scenarios` manages *user* scenarios in a workspace (bundled scenarios
are read-only, from the core package):

| Function | Purpose |
|---|---|
| `list_scenarios(project_root)` | Bundled + user scenarios (`source`, `type`, `default`) |
| `get_scenario(project_root, name, version=…)` | Raw YAML (user shadows bundled) |
| `save_scenario(project_root, name, city_dir, complete=…)` | Freeze a city's config |
| `apply_scenario(project_root, name, city_dir)` | Point the city at a scenario |
| `write_scenario` / `delete_scenario` / `gc_scenarios` | Author / remove user scenarios |
| `set_scenario_ruleset` / `get_scenario_ruleset` | Read/write one ruleset in a scenario |

Bundled names cannot be overwritten or deleted.
