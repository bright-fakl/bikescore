# Retrospectives

Per-phase lessons for `bikescore-app`. The authoritative learning loop (spec issues,
memory) lives in the bna-core process repo; this page is the app-facing summary.

## B5 — web + CLI shell

- **The port is re-pointing, not rewriting.** The web/CLI came over from bna-core largely by
  copy + a mechanical import re-map (`bikescore.services.*` → `bikescore_app.bna.services.*`,
  `bikescore.engine` → `bikescore_app.engine.engine`, `export_registry`/`stages.export` →
  the app's `export_context`, etc.). The real work was the handful of genuine seams:
  - The app's `RunService` is synchronous (`run`); the web needs the **prepare/execute
    split**, so those two methods were added (delegating to the engine, which already had
    them).
  - `get_registry()` (a global stage registry) is gone from core; call sites bind to the
    active algorithm via `pipeline_registry` (`stage_registry` / `pipeline_order`).
  - Export over a *stored run* (run-store `ExportContext`) is orchestration; core's export is
    `ScoreResult`-shaped. `bna/export_context.py` bridges the two.
  - A few run-store query methods the CLI/web assumed (`get_run_datasets`, `get_dependents`)
    weren't in the ported service and were added.
- **Schema-driven editors kill duplication.** The frontend `IntersectionAttributesEditor`
  mirrored core's `STRESS_REQUIRED_ATTRIBUTES` as a hardcoded `Set`. The fix: the server
  publishes a per-attribute `required` flag from core, the client reads it, and a test
  grep-asserts the bundle has no mirror.
- **Core gap: DSL analysis.** `bikescore.decision.analysis` is not yet in the core release
  (spec-issue `OPEN-38k-decision-analysis`). A single app seam
  (`bna/decision_analysis.py`) degrades advisory checks to empty and 503s the dedicated
  analysis endpoints — auto-upgrading when core ships the module. None of this is in the B5
  gate.
