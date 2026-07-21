# Caching & reuse

The app avoids recomputing a stage whose output it already has. Reuse is
**content-addressed**: each stage is identified by a hash of everything that determines
its output, and a run reuses any cached stage whose hash matches. There is no base run
and no lookback chain — a cache hit is a hit regardless of which run produced it.

This page documents the hashing contract. For how a run is planned and windowed, see
[Content-addressed runs](../how-it-works/runs.md).

## The stage hash

For a stage, the engine computes:

```
stage_hash = SHA256(
    name
    + version
    + json(sorted(input_hashes))
    + canonical(config_slice)
)[:12]
```

where

- **`name`** — the stage's unique name (`StageSpec.name`).
- **`version`** — the author-declared cache-buster (`StageSpec.version`), bumped on a
  behavioural change to the stage's computation.
- **`input_hashes`** — the hashes of the stage's **upstream** stage outputs plus the
  **content hashes** (SHA-256 of file bytes) of its declared dataset inputs. Sorted, so
  ordering never affects the hash.
- **`config_slice`** — only the config fields *this* stage reads, canonicalised to
  key-sorted, whitespace-stripped JSON (`canonical_param_snapshot`).

The 12-hex-char digest is the stage's identity and the basename of its output directory.

### The config-slice — the core↔app contract

The engine is domain-free: it never names a concrete config type. It obtains a stage's
config-slice through the injected plugin hook `slice_config(config, stage_name)` (for
BNA, core's `config_slice_for_stage`). The core's `_STAGE_CONFIG_FIELDS` map declares
which top-level config fields each stage reads — that map, plus each stage's `version`,
is the **orchestration contract**: the app hashes over it, so it must stay accurate.
A stage that reads a config field not in its slice would reuse a stale cache when that
field changes — a silent parity bug, not a crash. The core's access-audit test keeps the
declared slice honest.

## What invalidates what

Because the hash is a deterministic function of `(name, version, upstream hashes, dataset
hashes, config-slice)`, invalidation is precise:

| Change | Recomputes |
|---|---|
| Edit a config field one stage reads | that stage + all descendants |
| Swap a dataset input (new OSM/boundary/census file) | every stage consuming it, downstream |
| Bump a stage's `version` | that stage + all descendants |
| Nothing | nothing — a full run raises `NoStagesComputeError` |

Stages that read *no* config field (e.g. a stage whose config-slice is empty) are
invalidated only by their upstream and dataset inputs.

## The determinism invariant

Content-addressed reuse silently assumes each stage's output is a **deterministic
function** of `(config-slice, upstream hashes, dataset hashes, version)` and nothing
else — no unseeded RNG, wall-clock timestamps, environment reads, or unordered output.
A stage that violates this produces a silent parity bug (two runs share those four
inputs, so the app reuses a cached output that no longer matches), not a crash.

A stage that cannot honour the invariant — because it wraps a nondeterministic or foreign
computation — sets `cacheable=False`. It then **always recomputes**; the run still
proceeds and its downstream stays content-addressed on the stage's *actual* output hash,
so you lose reuse at that node only, never the ability to orchestrate. The safe default
for anything uncertain is `cacheable=False` — correctness over reuse.

## The content store

Cache entries live in the run store's `computed_stages` table
(`<workspace>/.bikescore/metadata.db`), keyed by `stage_hash`, each pointing at the
output directory `outputs/<stage>/<stage_hash>/`. A stage is reused only when both the
row **and** its directory still exist on disk — a deleted directory reads as a cache miss
and recomputes cleanly. Two runs that produce the same stage output share one row and one
directory, so the cache dedups across runs automatically.

Dataset content hashes are computed from file bytes at plan time; the dataset store's
naming, versioning, and provenance are a separate concern (the app's dataset service),
not part of the run cache.
