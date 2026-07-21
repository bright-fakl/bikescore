# Installation

`bikescore-app` requires Python 3.11+ and the `bikescore` core library.

## From source (development)

The app consumes the core as an editable path checkout (a sibling directory):

```
BNA/
  bikescore/       ← the scoring core
  bikescore-app/   ← this repo
```

```bash
cd bikescore-app
uv sync            # installs bikescore (editable) + fastapi/uvicorn + dev tools
```

This installs the `bikescore` console script (the full orchestration CLI) into the
environment:

```bash
uv run bikescore --help
```

## Runtime dependencies

The app adds only the orchestration substrate on top of the core's scientific stack:

- **fastapi** + **uvicorn** — the web API and dev server.
- **anyio** — async plumbing for the background run executor.
- Run-store persistence uses the standard-library **`sqlite3`** — there is no ORM or
  database-driver dependency.

The web UI is a **pre-built** React bundle shipped inside the package
(`bna/web/static/`); serving it needs no Node.js. Node is only needed to *rebuild* the
frontend from `webui/` — see [Frontend](development/frontend.md).

## The web UI extra

FastAPI/uvicorn are hard dependencies, so `bikescore web` works out of the box:

```bash
uv run bikescore web           # serves API + UI on http://localhost:8000
```

## Workspace location

By default the app stores projects under the platform data dir
(`~/.local/share/bikescore/projects`). Override per-invocation with the
`BIKESCORE_PROJECT_ROOT` environment variable, or persistently via
`bikescore settings` (see the [CLI reference](reference/cli.md)).
