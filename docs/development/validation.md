# Validation

There is **one** comparison implementation — in the core `bikescore` library — and two
entry points onto it. `bikescore` does not re-implement parity; its
`ValidationService` is a thin *workspace wrapper* that resolves a stored run's stage
output directories and hands them to the core comparators, so the app and the core
validate through identical code.

```
core test harness ──┐
                    ├──▶  bikescore_bna.parity.validate_result / compare_stage
app ValidationService ┘        └── bikescore_bna.validation.compare_dataframes
```

## What the service adds

`bikescore_bna.parity.validate_result(result, reference_dir, …)` takes a core `ScoreResult`
(a `{stage: output_dir}` map) and a reference directory laid out as
`<reference_dir>/<stage>/<file>.parquet`. The app's only job is *workspace resolution*:
turn a stored `run_id` into that `{stage: output_dir}` map.

```python
from bikescore.bna.services import ValidationService

svc = ValidationService(city_dir)
reports = svc.validate_run(
    reference_dir,          # <stage>/<file>.parquet reference (e.g. the frozen oracle)
    run_id=None,            # None → most recent run with stage outputs
    stages=None,            # optional stage/case filter
)
```

Internally:

1. `resolve_run_stage_dirs(run_id)` reads `run_stages ⋈ computed_stages` and maps each
   `stage_name` to its cached `output_directory` (absolute path).
2. Those dirs are wrapped in a core `ScoreResult`.
3. `validate_result(...)` is called with `KNOWN_DEVIATIONS` (the accepted SQL-parity
   deviations baked into core) — returning one `StageParity` per stage output.

A `StageParity` whose `report is None` was *skipped* (reference or computed file
absent); otherwise `report.passed` is the verdict.

## The parity gate

Because parity is a property of the *algorithm*, the authoritative check lives in the
core test suite (`score_city` output vs the reference parquet, no workspace). The app's
`ValidationService` is the workspace-convenience wrapper over the same comparators.

The app's own end-to-end gate (`tests/test_b4_roundtrip.py`) exercises the whole service
layer — `AcquireService` → `RunService.run` → `ValidationService.validate_run` — against
the frozen bna-core Aspen oracle, proving the workspace path lands on the same bytes as
`score_city`.
