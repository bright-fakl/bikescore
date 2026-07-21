# Configuration

The scoring **config type** (`BNAConfig`, the sub-configs, and the per-stage hash
slice) lives in the core `bikescore` library — see the core docs for the field
reference. This page covers the *workspace* half that `bikescore-app` adds on top:
how a city's on-disk configuration is layered into an effective `BNAConfig`, how each
resolved value's **provenance** is tracked, and how a city is frozen to a scenario.

All of this lives in `bikescore_app.bna.config_resolver` and
`bikescore_app.bna.city_config`.

## The layers

A city resolves from **exactly one** scenario (there is no scenario *stack*). The
effective config for a run is built up in a fixed order, last-wins:

```
scenario (self-contained structural source)
  ⊕ city overrides   (scalar-only locale facts, from bikescore.yaml)
  ⊕ --set            (per-run scalar one-offs)
  ⊕ destination filter (city include/exclude — can only shrink the active set)
```

A run-level `--scenario` **replaces** the city's scenario for that run (it does not
stack on top of it).

### `bikescore.yaml`

Each city directory holds one `bikescore.yaml` (parsed by `city_config.load_city_config`):

```yaml
scenario: default        # the ONE scenario this city resolves from (legacy key: base)
dataset: 01KW7Q…         # active dataset id; --dataset overrides per run
overrides:               # SCALAR-ONLY locale facts
  city:
    default_speed: 25
```

`overrides` is a **scalar-only** layer — rulesets, destinations, and attributes are
scenario-only and are rejected here (`validate_overrides`). This keeps structural,
producer/consumer-coupled content together in the scenario.

### Scenarios

Two scenario *kinds* load differently:

- **`type: complete`** — read as the self-contained structural source. The structural
  namespaces (attributes, rulesets, destinations, intersection attributes) are
  **block-replaced** honouring deletion: a name the scenario omits is *gone*, not
  re-inherited from package defaults.
- **sparse / untyped** — read as additive deltas over `BNAConfig.with_defaults()`.

Scenario *names* resolve against the workspace: a user scenario at
`project_root/scenarios/{name}.yaml` shadows a bundled one of the same name. Bundled
scenarios come from the core package (`bikescore.scenarios`). See
[Service & API](api.md#scenario-management) for the management functions.

## Resolving a config

```python
from bikescore_app.bna.config_resolver import resolve_config

config, provenance = resolve_config(
    city_dir,
    run_scenarios=["default"],          # optional per-run --scenario (replaces)
    run_set={"city.default_speed": "30"},  # optional per-run --set (scalar, coerced)
)
```

`resolve_config` returns the effective `BNAConfig` **and** a `provenance` dict.

### Provenance

`provenance` maps each *set* entry to the layer that set it:

| Value | Meaning |
|---|---|
| `scenario:<name>` | Came from a sparse scenario delta |
| `city` | Came from a city override |
| `--set` | Came from a per-run one-off |

A `type: complete` scenario is the **baseline** — its values carry no provenance (only
city overrides, `--set`, and sparse deltas do), so provenance reads as "what changed
from the baseline" for `city config` / effective-config displays. Keys not present in
`provenance` are package/scenario defaults.

## Per-stage parameters

`effective_stage_params(config, stages)` returns
`{stage: config_slice_for_stage(config, stage)}` — the exact per-stage slice the engine
hashes over. This is the app↔core hashing contract; the run store records it in each
run's `config_snapshot["params"]`.

## Freezing and diffing

- `serialize_complete_config(config)` (re-exported from core) → a `type: complete`
  scenario dict with every field explicit (no inheritance). Used by
  `scenario save --complete`.
- `sparse_config_diff(config)` → only the entries that differ from package defaults,
  the `type: sparse` form. Used by `scenario save` (default), upgrade-friendly.

Both back the scenario-management `save_scenario` helper.
