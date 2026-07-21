"""Static stage metadata — descriptions, inputs, and outputs for each pipeline stage."""

from __future__ import annotations

STAGE_DESCRIPTIONS: dict[str, dict] = {
    "parse": {
        "label": "Parse",
        "description": (
            "Parse OSM PBF into ways, nodes, and POIs. "
            "Removes footpaths that explicitly prohibit cycling (bicycle=no/path)."
        ),
        "inputs": ["osm_pbf", "boundary"],
        "outputs": ["ways_df", "nodes_df", "poi_raw"],
    },
    "attributes": {
        "label": "Attributes",
        "description": (
            "Classify road functional class, bike infrastructure type (track, lane, "
            "sharrow, buffered_lane), and on-street parking presence."
        ),
        "inputs": ["ways_df"],
        "outputs": ["ways_df"],
    },
    "segment": {
        "label": "Segment",
        "description": (
            "Split ways at intersection nodes into road segments. "
            "Extracts the trail network separately."
        ),
        "inputs": ["ways_df", "nodes_df"],
        "outputs": ["segments_df", "trails_df"],
    },
    "stress": {
        "label": "Stress",
        "description": (
            "Assign traffic stress levels (1-3) to each segment and intersection "
            "using configurable RuleSets. Applies functional class adjustments first."
        ),
        "inputs": ["segments_df", "nodes_df"],
        "outputs": ["segments_df"],
    },
    "census": {
        "label": "Census",
        "description": (
            "Load census blocks for the city. For US cities, reads the TIGER/Line shapefile "
            "or parquet and filters blocks ≥50% inside the boundary. For non-US cities, "
            "generates a synthetic 200m grid with uniform population (100/cell)."
        ),
        "inputs": ["census_blocks_file", "boundary"],
        "outputs": ["blocks_gdf"],
    },
    "graph": {
        "label": "Graph",
        "description": (
            "Build the CSR adjacency matrix (net_verts + net_links) "
            "for low-stress and high-stress Dijkstra. Associates census blocks with road IDs."
        ),
        "inputs": ["segments_df", "blocks_gdf", "boundary"],
        "outputs": ["graph"],
    },
    "connectivity": {
        "label": "Connectivity",
        "description": (
            "Run Dijkstra from each block origin to all reachable blocks "
            "under both low-stress and high-stress networks. "
            "This is the longest-running stage (~10 min for DC)."
        ),
        "inputs": ["graph"],
        "outputs": ["connectivity_df"],
    },
    "destinations": {
        "label": "Destinations",
        "description": (
            "Cluster OSM POIs into 13 destination types "
            "(schools, parks, hospitals, retail, etc.) within the city boundary."
        ),
        "inputs": ["poi_raw", "blocks_gdf", "boundary"],
        "outputs": ["destinations_dfs"],
    },
    "jobs": {
        "label": "Jobs",
        "description": "Aggregate LODES OD employment data to census block level.",
        "inputs": ["lodes_main", "lodes_aux"],
        "outputs": ["jobs_df"],
    },
    "scores": {
        "label": "Scores",
        "description": (
            "Compute per-block BNA scores: people, opportunity, and overall. "
            "Uses trail reverse-Dijkstra and NUMERIC(16,4) rounding."
        ),
        "inputs": ["connectivity_df", "blocks_gdf", "destinations_dfs", "jobs_df", "trails_df", "graph"],
        "outputs": ["block_scores_df"],
    },
    "neighborhood": {
        "label": "Neighborhood",
        "description": (
            "Aggregate block scores to neighborhood (city-level) summary statistics. "
            "Produces score_inputs, overall_scores, ways, and paths outputs."
        ),
        "inputs": ["block_scores_df", "blocks_gdf", "segments_df", "destinations_dfs"],
        "outputs": ["neighborhood_result"],
    },
}


# Curated display dependency map for the DAG visualization (web-layer concern).
# This is a simplified UX view of the pipeline flow, distinct from the precise
# execution DAG in `bikescore_app.engine.dag` (which is derived from BaseStage.DEPENDS_ON
# and includes internal data dependencies like parse→segment). Relocated from
# the retired pipeline.py BASE_STAGE_DEPENDENCIES (Phase 29a).
STAGE_DISPLAY_DEPENDENCIES: dict[str, list[str]] = {
    "parse":        [],
    "attributes":   ["parse"],
    "segment":      ["attributes"],
    "stress":       ["segment"],
    "census":       [],
    "graph":        ["stress", "census"],
    "connectivity": ["graph"],
    "destinations": ["parse"],
    "jobs":         [],
    "scores":       ["connectivity", "destinations", "jobs"],
    "neighborhood": ["scores"],
}
