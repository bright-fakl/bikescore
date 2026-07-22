# Web UI

`bikescore web` serves the FastAPI backend and the built React single-page app on
`http://localhost:8000` (`--host` / `--port` to change). The UI proxies to the API under
`/api`; all client-side routes live under the `/_/` prefix, and a SPA catch-all serves
`index.html` for any non-`/api` path.

```bash
uv run bikescore web              # API + UI
uv run bikescore api              # API only (for a separately-served or dev frontend)
```

## What the UI covers

- **Cities** — create a city, view its config, manage the applied scenario stack.
- **Datasets** — acquire OSM/census/LODES, browse versions, set the active dataset.
- **Runs** — launch a run (scenario/`--set`/dataset selection, `--like` seed, stage window),
  watch progress (the frontend polls the run manifest), compare two runs (config diff +
  spatial delta), and inspect per-stage metadata.
- **Map / results** — a run-scoped GeoJSON endpoint
  (`/api/cities/{slug}/runs/{run_id}/geojson/{layer}`) builds display layers — `ways`
  (stress), `census_blocks`, `intersections`, `destinations`, `boundary` — off the completed
  run through the app's export orchestration and the core export targets.
- **Editors** — structured editors for scenarios (config domains, rules via the DSL
  RuleBuilder, destination catalogs, way/intersection attributes) and for a city's override
  layer.

## Schema-driven editors (no mirrored invariants)

The config/rule/catalog editors are BNA-schema-aware and live in the app, but they **read
invariants from the server, which reads them from core** — they never re-declare a
core-owned set. For example, which intersection attributes the stress model *mandates* is
owned by `bikescore_bna.intersection_attributes.STRESS_REQUIRED_ATTRIBUTES`; the backend
publishes it per-attribute as a `required` flag and the editor honours that flag. This kills
the silent-drift class of bug (index §8.2).

!!! note "Rule/config static analysis"
    The rule-builder's *analysis* actions (unreachable/exhaustiveness/coverage) and the
    config editors' advisory variable hints depend on the core DSL analysis module. If the
    installed core does not ship it, those advisories degrade to empty and the dedicated
    analysis endpoints return HTTP 503 — the editors themselves stay fully functional. See
    spec-issue `OPEN-38k-decision-analysis`.
