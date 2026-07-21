# Frontend

The web UI is a React + TypeScript app built with Vite. Its source lives in `webui/`; the
build output is committed into the package at `src/bikescore_app/bna/web/static/` so the app
serves the UI with no Node.js at runtime.

## Layout

```
webui/
  src/
    api/          ← typed API client + request/response types (mirror the backend schemas)
    pages/        ← top-level routes (Cities, RunDetail, ScenarioDetail, RunComparison, …)
    components/   ← shared widgets, incl. config/ editors and the DSL RuleBuilder
    test/         ← vitest + @testing-library component tests
  vite.config.ts  ← build config + copyToStatic plugin
```

## Build

```bash
cd webui
npm install
npm run build     # tsc -b && vite build; the copyToStatic plugin syncs dist/ → ../src/…/web/static/
npm run dev       # Vite dev server on :5173, proxying /api → :8000
npm test          # vitest
```

`vite.config.ts` pins deterministic asset names (`assets/index.js`, `index.css`,
`maplibre-gl.js`) and, on `closeBundle`, copies them into the Python package's `static/`
directory. After changing the frontend, **rebuild and commit the regenerated `static/`
assets** alongside the source.

## Consuming core schema, not mirroring it

Editors must not hardcode a copy of a core-owned invariant (a required-attribute set, a
field/enum list) — mirrored constants drift silently (index §8.2). The pattern: the server
(which can import core) publishes the invariant, and the client reads it. See the
`IntersectionAttributesEditor`, which reads a per-attribute `required` flag from the API
rather than re-declaring the mandated set. `tests/test_b5_web.py` grep-asserts the bundle
carries no such mirror.

!!! note "Pre-existing flaky tests"
    A few map/list component tests (`RunList`, `RunComparison` map tab) are flaky under jsdom
    because maplibre-gl needs a real WebGL context; they are unrelated to app logic and are
    not part of any gate.
