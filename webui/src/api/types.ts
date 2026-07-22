// ── Run-detail types (used by DAG node overlay and city.runs[]) ──────────────

export type StageStatus =
  | 'not_started'
  | 'running'
  | 'completed'
  | 'cache_hit'
  | 'failed'
  | 'aborted'

export interface StageStatusInfo {
  name: string
  status: StageStatus
  hash: string | null
  wall_time: number | null
  metrics: Record<string, unknown>
  error: string | null
}

export interface RunIntent {
  from_stage: string | null
  until_stage: string | null
}

// city.runs[] entries — status matches run_manifests.status (Phase 29f: sourced from RunService)
export interface RunInfo {
  run_id: string
  city_slug: string
  run_name: string | null
  started_at: string
  updated_at: string
  status: 'pending' | 'running' | 'complete' | 'failed'
  stages: Record<string, StageStatusInfo>
  progress: number
  intent?: RunIntent | null
}

// ── Phase 22c API types ───────────────────────────────────────────────────────

/** Returned by GET /api/cities/{slug}/runs (list endpoint) */
export interface RunSummary {
  run_id: string
  city_slug: string
  run_name: string | null
  started_at: string
  updated_at: string
  status: string
  progress: number
  intent: RunIntent | null
  has_log: boolean
  dataset_id: string
  pipeline_version: string
  protected: boolean
  stage_count?: number
}

/** Returned by GET /api/runs/{run_id} */
export interface RunManifest {
  run_id: string
  name: string
  city_slug: string
  pipeline_version: string
  dataset_id: string
  config_params: Record<string, unknown>
  stage_hashes: Record<string, string>
  computed_in_this_run: string[]
  status: string
  protected: boolean
  tags: string[]
  created_at: string
  completed_at: string | null
  intent?: RunIntent | null
}

/** Returned by GET /api/runs/{run_id}/stages */
export interface ComputedStage {
  hash: string
  stage_name: string
  stage_version: string
  pipeline_version: string
  input_hashes: string[]
  dataset_id: string
  param_snapshot: Record<string, unknown>
  output_summary: Record<string, unknown>
  created_at: string
  status: string
}

export interface DiffEntry {
  stage: string
  param_key: string
  old_value: unknown
  new_value: unknown
}

export interface RunComparison {
  run_id_a: string
  run_id_b: string
  config_diff: DiffEntry[]
  output_diff: { stage: string; run_a_hash?: string | null; run_b_hash?: string | null; differs: boolean }[]
}

export interface SpatialDeltaFeature {
  type: 'Feature'
  properties: {
    road_id: number
    delta_class: 'improved' | 'worsened' | 'unchanged'
    stress_a: number | null
    stress_b: number | null
  }
  geometry: GeoJSON.Geometry
}

export interface SpatialDeltaFeatureCollection {
  type: 'FeatureCollection'
  features: SpatialDeltaFeature[]
}

export interface StagePlan {
  stage_name: string
  action: 'compute' | 'reuse' | 'force' | 'skip'
  reason: string
  reuse_hash: string | null
}

export interface RunPlan {
  stages: StagePlan[]
}

// ── Workspace ────────────────────────────────────────────────────────────────

export interface RuleSetMeta {
  description: string
  tags: string[]
  source_file: string | null
  content: Record<string, unknown>
}


export interface WorkspaceParamsSchemaResponse {
  stages: Record<string, Record<string, unknown>>
}

export interface WorkspaceResponse {
  dataset_id: string | null
  params: Record<string, Record<string, unknown>>
  rule_sets: Record<string, RuleSetMeta>
  modified_at: string
}

// ── Datasets (Phase 22c) ──────────────────────────────────────────────────────

export interface DatasetResponse {
  dataset_id: string
  name: string
  description: string
  source_url: string | null
  acquired_at: string
  size_mb: number
  file_refs: string[]
  source_available: boolean
  protected: boolean
  tags: string[]
  run_count: number
}

export interface DeletionSummary {
  runs_deleted: number
  stages_deleted: number
  bytes_reclaimed: number
}

// ── City ─────────────────────────────────────────────────────────────────────

export interface CityInfo {
  slug: string
  name: string
  region: string | null
  country: string
  fips: string | null
  tag: string | null
  geofabrik_region: string | null
  project_dir: string | null
  runs: RunInfo[]
  cache_size_mb: number
  active_dataset_id: string
  active_dataset_label: string
}

// ── DAG (used for workspace view) ─────────────────────────────────────────────

export interface DagNode {
  id: string
  label: string
  description: string
  inputs: string[]
  outputs: string[]
  dependencies: string[]
  status: StageStatusInfo
  version_count: number
  computed_hash: string | null
  is_pinned: boolean
  pinned_folder?: string | null
  config_mismatch?: boolean
}

export interface DagEdge {
  source: string
  target: string
}

export interface DagResponse {
  nodes: DagNode[]
  edges: DagEdge[]
}

// ── RunStageMeta (cities/{slug}/runs/{id}/stages/{stage}) ─────────────────────

export interface RunStageMeta {
  stage: string
  full_hash?: string | null
  content_hash?: string | null
  created_at: string
  wall_time?: number | null
  bna_core_version?: string | null
  config?: Record<string, Record<string, unknown>> | null
  upstream_hashes?: Record<string, string> | null
  metrics?: Record<string, unknown> | null
}

// ── Validation ────────────────────────────────────────────────────────────────

export interface ValidationColumnDiff {
  n_differ: number
  max_diff: number | null
  passed: boolean
}

export interface ValidationReport {
  stage: string
  city: string
  passed: boolean
  rows_total: number
  rows_differing: number
  wall_time_seconds: number | null
  columns: Record<string, ValidationColumnDiff>
}

// ── Acquire ───────────────────────────────────────────────────────────────────

export interface AcquireEvent {
  type: 'acquire_start' | 'acquire_step' | 'acquire_complete' | 'acquire_error'
  job_id: string
  acquire_type?: string
  step?: string
  status?: 'started' | 'done'
  message?: string
  dataset_id?: string
  created_at?: string
  changed?: boolean
  error?: string
}

// ── Stage versions ────────────────────────────────────────────────────────────

export interface StageVersionInfo {
  hash: string
  folder: string
  created_at: string
  wall_time: number | null
  size_mb: number
  is_current: boolean
}

export interface StageVersionsResponse {
  stage: string
  computed_hash: string | null
  versions: StageVersionInfo[]
}


// ── Export / PBF / Scenario (Phase 29e) ──────────────────────────────────────
export interface ExportTargetInfo {
  target: string
  owner_stage: string
  requires: string[]
  formats: string[]
  bundles: string[]
}
export interface ExportBundleInfo {
  name: string
  targets: string[]
  versioned_dir: boolean
  write_readme: boolean
}
export interface ExportResult {
  output_dir: string
  written: string[]
  skipped: string[]
}
export interface PbfEntry {
  path: string
  name: string
  url: string | null
  downloaded_at: string | null
  size_mb: number
  sha256: string
}
export interface PbfGcResult {
  removed: string[]
  reclaimed_mb: number
  dry_run: boolean
}
export interface ScenarioInfo {
  name: string
  source: string
  description: string
  type?: string  // 'complete' | 'sparse'; absent = 'sparse'
  default?: boolean
}
export interface ScenarioContent {
  name: string
  content: string
}


// ── Phase 30g — editing redesign ──────────────────────────────────────────────

export interface CityConfigRaw {
  base?: string | null   // the single scenario this city resolves from
  dataset: string | null
  overrides: Record<string, Record<string, unknown>>
}

export interface RuleCatalogField {
  name: string
  kind: 'frame' | 'derived'
  type: 'enum' | 'int' | 'float' | 'bool' | 'str'
  domain: (string | number | boolean)[] | null
  provider: string | null
}

export interface RuleCatalog {
  ruleset: string
  fields: RuleCatalogField[]
  ops: string[]
  unary_ops: string[]
  list_ops: string[]
}

// Canonical decision model (mirrors bikescore_bna.decision.model)
export interface DecisionClause {
  field: string
  op: string
  value?: unknown
}
export interface DecisionRule {
  id: string
  when: DecisionClause[]
  set: Record<string, unknown>
  source?: Record<string, unknown>
}
export interface DecisionTable {
  rules: DecisionRule[]
  default?: Record<string, unknown> | null
}
export interface DecisionPass {
  name: string
  table: DecisionTable
  after?: string | null
}
export interface DecisionDoc {
  name: string
  passes: DecisionPass[]
}

// Terse authored decision (Phase 35m — mirrors bikescore_bna.decision.loader.decision_to_terse).
// A `when` is field→matcher (scalar ⇒ eq, list ⇒ in, `$set` ⇒ in a named set,
// `$var:x` ⇒ eq a config var, `{op: val}` ⇒ explicit op, unary word ⇒ present/…).
// A `set` value is a scalar or a typed object ({$lookup,map,default}, {$var}, {$apply,…}).
export type TerseMatcher =
  | string | number | boolean | null
  | (string | number | boolean)[]
  | Record<string, unknown>
// A `for:` sweep comes in two forms (Phase 37):
//   • cartesian — {var: [values]} → the cartesian product of the per-var lists.
//   • zip / paired — [{var: value}, …] → one iteration per binding, in lockstep.
// The zip form expresses mirror-paired tables (ft→left / tf→right) the cartesian
// product cannot. `isZipFor` discriminates at runtime (a list ⇒ zip).
export type CartesianFor = Record<string, (string | number | boolean)[]>
export type ZipFor = Array<Record<string, string | number | boolean>>
export type ForSpec = CartesianFor | ZipFor
export function isZipFor(f: unknown): f is ZipFor { return Array.isArray(f) }

// A terse rule node is either a leaf ({when?, set}) or a scope/block node
// ({when?, for?, rules}). A scope's `when` ANDs into every descendant; a `when`-less
// child is the scope default. A block `for:` sweeps the sub-tree (cartesian or zip,
// composing with the enclosing pass sweep). `set` xor `rules` (the loader rejects
// both). Phase 36g; zip form Phase 37.
export interface TerseRule {
  id?: string
  when?: Record<string, TerseMatcher>
  set?: Record<string, unknown>
  for?: ForSpec
  rules?: TerseRule[]
}
export interface TersePass {
  name: string
  after?: string | null
  for?: ForSpec
  rules: TerseRule[]
  default?: Record<string, unknown> | null
}
export interface TerseDecisionDoc {
  name?: string
  sets?: Record<string, (string | number | boolean)[]>
  predicates?: Record<string, Record<string, unknown>>
  passes: TersePass[]
}

export interface RuleDecisionResponse {
  ruleset: string
  decision: DecisionDoc
  // Phase 35m — the compact authored form the RuleBuilder reads/edits (for-sweeps,
  // named sets, lookups un-expanded). `decision` stays as the canonical view.
  terse: TerseDecisionDoc
  is_custom: boolean
  output_fields: string[]
  referenced_fields: string[]
  field_values: Record<string, unknown[]>
}

export interface ValidationIssue {
  severity: 'error' | 'warning'
  code: string
  message: string
  rule: string | null
}
export interface ValidationResult {
  ok: boolean
  issues: ValidationIssue[]
}

export interface ContextGroup {
  outputs: Record<string, unknown>
  contexts: number
}
export interface AnalyzeResult {
  contexts: {
    fields: string[]
    outputs: string[]
    n_cells: Record<string, number>
    n_contexts: number
    groups: ContextGroup[]
  } | null
  context_error: string | null
  issues: ValidationIssue[]
}

export interface EffectiveConfigResult {
  params: Record<string, Record<string, unknown>>
  provenance: Record<string, string>
}

export interface DestinationCatalog {
  name: string
  source: 'bundled' | 'project' | 'city'
  type_count: number
}

export interface EffectiveDestination {
  name: string
  display_name: string
  category: string
  enabled: boolean
  weight: number | null
  source_catalog: string | null
}

export interface ScenarioDestinationsBody {
  catalog?: string | null
  replace?: boolean | null
  types?: Record<string, unknown>[] | null
}

export interface CityDestinationFilterResponse {
  filter_mode: 'include' | 'exclude' | 'none'
  types: string[]
}

export interface CityDestinationFilterBody {
  filter_mode: 'include' | 'exclude' | 'none'
  types: string[]
}

// ── Phase 33c — attributes ──────────────────────────────────────────────────────

export interface ScenarioAttributeInfo {
  name: string
  extra_tags: string[]
  after: string[]
  description: string | null
  // A primary attribute (Phase 35g) carries `osm_tag` and no `compute`; a DSL
  // DecisionAttribute carries `compute` and no `osm_tag`.
  osm_tag?: string | null
  compute?: TerseDecisionDoc
  // Phase 35n: false => internal scratch column (computed, dropped before stage write).
  persist?: boolean
}

export interface EffectiveAttributeInfo {
  name: string
  type: 'built-in' | 'custom'
  after: string[]
  persist?: boolean
  extra_tags: string[]
  description: string | null
  osm_tag?: string | null
}

/** One attribute in the effective (inherited + declared) scenario view (Phase 35e). */
export interface ScenarioAttributeEffective {
  name: string
  origin: 'inherited' | 'overridden'
  type: 'built-in' | 'custom'
  extra_tags: string[]
  after: string[]
  description: string | null
  // Phase 35n: false => internal scratch column (not written to the stage output).
  persist?: boolean
}

export interface ScenarioAttributesEffectiveResponse {
  declared: ScenarioAttributeInfo[]
  effective: ScenarioAttributeEffective[]
}

export interface AttributeBody {
  name: string
  extra_tags: string[]
  after: string[]
  description?: string
  // Exactly one of `osm_tag` (primary) or `compute` (DSL) is sent (Phase 35g).
  osm_tag?: string
  compute?: TerseDecisionDoc
}

// ── Phase 34l — scenario editor (top-level, no city slug) ─────────────────────

export interface ScenarioConfigEffective {
  scoring: { people: number; category_weights: Record<string, number> }
  graph: { low_stress_threshold: number; extra_thresholds: number[]; link_stress_model: string }
  connectivity: Record<string, unknown>
  globals: Record<string, unknown>
  city: Record<string, unknown>
  variables: Record<string, unknown>
  intersection_attributes: IntersectionAttribute[]
}

export interface ScenarioConfigResponse {
  declared: Record<string, unknown>
  effective: ScenarioConfigEffective
  /** Phase 35h: $var: names referenced but not declared by this scenario → source list. */
  undeclared_variables?: Record<string, string[]>
  /** Phase 35h: declared variables that resolve to null (advisory). */
  null_variables?: Record<string, string[]>
  /** Phase 35h (city config only): override variables no rule/attribute references. */
  orphan_variables?: string[]
}

/** One row of a node matcher: tag → value (eq), null (present), '!' (absent), or list (in). */
export type MatchRow = Record<string, string | number | null | (string | number)[]>

export interface IntersectionAttribute {
  name: string
  match: MatchRow[]
  enabled: boolean
  /**
   * Server-computed: whether the stress model mandates this attribute's presence.
   * Sourced from core's STRESS_REQUIRED_ATTRIBUTES (index §8.2) so the editor never
   * re-declares the mandated set client-side. Absent on save payloads (server recomputes).
   */
  required?: boolean
}

/** PUT body for /scenarios/{name}/config — only the provided domains are written (sparse). */
export interface ScenarioConfigPut {
  scoring?: { people: number; category_weights: Record<string, number> }
  graph?: { low_stress_threshold?: number; extra_thresholds?: number[]; link_stress_model?: string }
  connectivity?: Record<string, unknown>
  globals?: Record<string, unknown>
  city?: Record<string, unknown>
  variables?: Record<string, unknown>
  intersection_attributes?: IntersectionAttribute[]
}

export interface ScenarioDestEffective {
  name: string
  display_name: string
  category: string
  enabled: boolean
  weight: number | null
}

export interface ScenarioDestinationsResponse {
  declared: string | { replace?: boolean | null; types?: unknown[] } | unknown[] | null
  effective: ScenarioDestEffective[]
}

// ── Phase 35a — destination catalog authoring ────────────────────────────────

/** One editable destination type (terse matchers, all keys present). */
export interface CatalogTypeEditor {
  name: string
  display_name: string
  score_id: string
  category: string
  weight: number | null
  clustering: string
  clustering_tolerance_m: number
  type: string
  enabled: boolean
  scoring: number[]
  match: {
    nodes: MatchRow[]
    areas: MatchRow[]
    exclude: MatchRow[]
    ways: MatchRow[]
  }
  human_explanation: string
  score_noun: string
  score_noun_singular: string
  score_noun_access: string
}

/** Editor view of a catalog returned by GET …/catalog/{name}/edit. */
export interface CatalogDetail {
  name: string
  source: 'bundled' | 'project' | 'city'
  editable: boolean
  description: string
  types: CatalogTypeEditor[]
}

/** POST (name in body) / PUT (name in path) catalog write payload. */
export interface CatalogWriteBody {
  name?: string
  description?: string
  types: CatalogTypeEditor[]
}
