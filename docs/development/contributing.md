# Contributing

`bikescore-app` is the orchestration half of the two-repo split; the scoring algorithm lives
in [`bikescore`](https://github.com/bright-fakl/bikescore). Contributions here concern the run
store, workspace, services, web UI, and CLI — **not** the algorithm.

## Setup

```bash
uv sync
uv run pytest -q -m "not slow"     # fast suite
uv run ruff check .                # lint (CI gate)
```

The Aspen parity tests (`-m slow`) need the frozen bna-core Aspen inputs and the core oracle;
they skip when absent. Point at them with `BIKESCORE_ASPEN_DATASETS` / `BIKESCORE_ASPEN_ORACLE`.
Run tests with `TMPDIR` on a large partition — the Aspen fixtures copy a 146 MB LODES file
per workspace.

## The two boundaries to respect

1. **Cross-repo:** the app may import `bikescore`; the core must never import
   `bikescore_app`.
2. **Intra-app:** `engine/` is a domain-free substrate and must not import `bna/`.

Both are enforced by `tests/test_import_guard.py`. Editors and any UI code must read
core-owned invariants from the published schema, not re-declare them (index §8.2).

## CI gates

`ruff check .`, the import guard, and `pytest -q` must pass. The frontend (`webui/`) is built
and committed into `bna/web/static/`; rebuild and commit those assets when you change the UI.
