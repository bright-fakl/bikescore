"""Pydantic response models for the BNA web API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class StageStatusInfo(BaseModel):
    name: str
    status: Literal[
        "not_started", "running", "completed", "cache_hit", "failed", "aborted"
    ] = "not_started"
    hash: str | None = None
    wall_time: float | None = None
    metrics: dict[str, Any] = {}
    error: str | None = None


class RunIntent(BaseModel):
    from_stage: str | None = None
    until_stage: str | None = None


class RunInfo(BaseModel):
    run_id: str
    city_slug: str
    run_name: str | None = None
    started_at: str
    updated_at: str
    status: Literal["pending", "running", "complete", "failed"]
    stages: dict[str, StageStatusInfo]
    progress: float
    intent: RunIntent | None = None


class DagNode(BaseModel):
    id: str
    label: str
    description: str
    inputs: list[str]
    outputs: list[str]
    dependencies: list[str]
    status: StageStatusInfo
    version_count: int = 0
    computed_hash: str | None = None
    is_pinned: bool = False
    pinned_folder: str | None = None
    config_mismatch: bool = False


class DagEdge(BaseModel):
    source: str
    target: str


class CityInfo(BaseModel):
    slug: str
    name: str
    region: str | None = None
    country: str
    fips: str | None = None
    tag: str | None = None
    geofabrik_region: str | None = None
    project_dir: str | None = None
    runs: list[RunInfo] = []
    cache_size_mb: float = 0.0
    active_dataset_id: str = ""
    active_dataset_label: str = ""


class RunRequest(BaseModel):
    run_name: str | None = None
    from_stage: str | None = None
    until_stage: str | None = None
    like_run_id: str | None = None
    # Run launcher (Phase 30g): appended scenario layers, one-off scalar --set
    # overrides, and a per-run dataset override. All compose through the resolver.
    scenarios: list[str] | None = None
    set_overrides: dict[str, str] | None = None
    dataset: str | None = None


class RunNameRequest(BaseModel):
    name: str


class RunStartResponse(BaseModel):
    run_id: str


# ── Version management ────────────────────────────────────────────────────────

class StageVersionInfo(BaseModel):
    hash: str
    folder: str = ""
    created_at: str
    wall_time: float | None = None
    size_mb: float = 0.0
    is_current: bool = False


class StageVersionsResponse(BaseModel):
    stage: str
    computed_hash: str | None = None
    versions: list[StageVersionInfo] = []


# ── Config / rules editing ────────────────────────────────────────────────────

class ConfigText(BaseModel):
    text: str


class CityCreate(BaseModel):
    name: str
    country: str = "united states"
    region: str | None = None
    tag: str | None = None
    fips: str | None = None          # explicit override; auto-looked-up for US when omitted
    template_slug: str | None = None
    skip_geo_validation: bool = False


class LoadTemplateRequest(BaseModel):
    stage: str
    folder: str


# ── Dataset + Acquire ─────────────────────────────────────────────────────────

class AcquireRequest(BaseModel):
    type: Literal["all", "geo", "census", "lodes"] = "all"
    fresh_osm: bool = False
    name: str = ""
    tags: list[str] = []


class ManualAcquireRequest(BaseModel):
    """Paths to locally available files on the server. Any omitted component is carried
    forward from the current active dataset."""
    pbf: str | None = None
    boundary: str | None = None
    census: str | None = None
    lodes_main: str | None = None
    lodes_aux: str | None = None
    pbf_is_clipped: bool = False
    name: str = ""
    tags: list[str] = []


class AcquireJobResponse(BaseModel):
    job_id: str


# ── Phase 22c service-layer schemas ──────────────────────────────────────────

class RunManifestResponse(BaseModel):
    run_id: str
    name: str = ""
    city_slug: str = ""
    pipeline_version: str = ""
    dataset_id: str = ""
    config_params: dict[str, Any] = {}
    stage_hashes: dict[str, str] = {}
    computed_in_this_run: list[str] = []
    status: str
    protected: bool = False
    tags: list[str] = []
    created_at: str
    completed_at: str | None = None
    error_message: str | None = None
    intent: RunIntent | None = None


class StagePlanResponse(BaseModel):
    stage_name: str
    action: Literal["compute", "reuse", "skip"]
    reason: str
    reuse_hash: str | None = None


class RunPlanResponse(BaseModel):
    stages: list[StagePlanResponse]


class ComputedStageResponse(BaseModel):
    hash: str
    stage_name: str
    stage_version: str = ""
    pipeline_version: str = ""
    input_hashes: list[str] = []
    dataset_id: str = ""
    param_snapshot: dict[str, Any] = {}
    output_summary: dict[str, Any] = {}
    created_at: str
    status: str = "ok"


class DatasetResponse(BaseModel):
    dataset_id: str
    name: str = ""
    description: str = ""
    source_url: str | None = None
    acquired_at: str
    size_mb: float = 0.0
    file_refs: list[str] = []
    source_available: bool = True
    protected: bool = False
    tags: list[str] = []
    run_count: int = 0


class RuleSetMetaResponse(BaseModel):
    description: str = ""
    tags: list[str] = []
    source_file: str | None = None
    content: dict[str, Any] = {}


class WorkspaceResponse(BaseModel):
    dataset_id: str | None = None
    params: dict[str, Any] = {}
    rule_sets: dict[str, RuleSetMetaResponse] = {}
    modified_at: str



class WorkspaceParamsSchemaResponse(BaseModel):
    """Per-stage config slices (scalar fields only; ruleset YAML omitted)."""
    stages: dict[str, dict[str, Any]] = {}


class DiffEntryResponse(BaseModel):
    stage: str
    param_key: str
    old_value: Any = None
    new_value: Any = None


class RunComparisonResponse(BaseModel):
    run_id_a: str
    run_id_b: str
    config_diff: list[DiffEntryResponse] = []
    output_diff: list[dict] = []


class IntegrityReportResponse(BaseModel):
    broken_runs: list[str] = []
    corrupt_output_dirs: list[str] = []
    orphaned_stages: list[str] = []
    unavailable_datasets: list[str] = []
    ok: bool = True


class DeletionSummaryResponse(BaseModel):
    runs_deleted: int = 0
    stages_deleted: int = 0
    bytes_reclaimed: int = 0


class TagsRequest(BaseModel):
    tags: list[str]


class WorkspaceSetDatasetRequest(BaseModel):
    dataset_id: str


class WorkspaceSetParamsRequest(BaseModel):
    params: dict[str, dict[str, Any]]


class GCRunRequest(BaseModel):
    dry_run: bool = False

