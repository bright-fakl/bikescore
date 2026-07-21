# Web backend

The backend is a FastAPI app assembled by `bikescore_app.bna.web.app.create_app(project_root,
reference_root)`. It mounts the route modules under `/api`, registers an exception handler
that maps `AnalysisUnavailable` → HTTP 503, and — if the built frontend is present — adds an
asset route plus a SPA catch-all.

## Request → service flow

Routes are thin: they resolve `{slug}` to a city directory (`_city_dir`, 404 if absent),
construct the relevant **service** over that directory, and translate service results/errors
into responses. All domain logic lives in `bna/services/`, never in the routes.

```
route handler → _run_service(request, slug) → RunService(city_dir) → engine + config resolver
```

## Background runs

`POST /api/cities/{slug}/run` returns a `run_id` immediately: it calls
`RunService.prepare_run` (fast — plans the run and writes the manifest with status
`running`), then submits `RunService.execute_run` to a shared thread pool (`RunManager`) so
the compute stages run off the event loop. The frontend polls
`GET /api/cities/{slug}/runs/{run_id}` for progress — there is no live socket. This
prepare/execute split is the same seam the CLI's synchronous `run` uses (both delegate to
`PipelineEngine`).

## Route table as a contract

Because the SPA catch-all serves `index.html` for any unmatched path, a *removed* route
returns a 200 (the SPA), not a 404 — so route removals cannot be asserted by HTTP status.
`tests/test_b5_web.py` instead asserts against the **collected route table** (walking the
included routers), verifying gate-critical routes are present and retired routes are absent.

## Map / results

`GET /api/cities/{slug}/runs/{run_id}/geojson/{layer}` builds a display GeoJSON layer by
resolving the stored run's stage outputs into a core `ExportContext`
(`bna/export_context.py`) and running the matching core export target's `build`. Results are
cached in-process keyed by the layer's source-stage content signature.
