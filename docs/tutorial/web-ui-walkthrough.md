# Web UI walkthrough

This guide takes a city from empty workspace to a scored map in the browser.

## 1. Start the server

```bash
uv run bikescore web
```

Open `http://localhost:8000`. The single-page app loads under the `/_/` route prefix; the
API lives under `/api`.

## 2. Create a city

From the Cities page, create a city by place name (e.g. *Aspen, Colorado*). This scaffolds a
project directory with a `city.toml` identity and an empty run store.

## 3. Acquire a dataset

On the city's Datasets panel, acquire the source data (OSM PBF, boundary, census, LODES). The
app downloads through the core acquire provider and registers the result as a versioned
`Dataset`; set it **active** so runs pick it up.

## 4. Launch a run

Open the run launcher:

- Optionally append one or more **scenarios**, add one-off `--set` overrides, or seed the
  selection from a prior run with **like**.
- Optionally restrict the **stage window** (`from` / `to`).
- Launch. The API returns immediately with a `run_id` and the run executes in the background;
  the page **polls** the run manifest and shows per-stage progress. Stages whose inputs and
  config are unchanged from a previous run are **reused** instantly (content-addressed), so
  only what actually changed recomputes.

## 5. Read the results

When the run completes:

- The **map** renders run-scoped GeoJSON layers — low/high-stress **ways**, **census
  blocks** shaded by neighborhood score, **intersections**, and **destinations** — built off
  the completed run's outputs.
- **Compare** two runs to see the config diff and a spatial delta of where scores changed.
- Inspect any stage's recorded metadata and metrics.

## 6. Export

Export a bundle (GeoJSON / Shapefile / CSV) to a calver-versioned directory, or pull an
individual layer — the same targets the map uses. From the CLI:

```bash
uv run bikescore export bundle bna --city aspen-colorado --to exports/
```
