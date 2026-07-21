import type {
  CityInfo,
  DagResponse,
  RunManifest,
  RunSummary,
  RunPlan,
  RunComparison,
  ComputedStage,
  WorkspaceParamsSchemaResponse,
  WorkspaceResponse,
  DatasetResponse,
  DeletionSummary,
  ValidationReport,
  StageVersionsResponse,
  SpatialDeltaFeatureCollection,
  ExportTargetInfo,
  ExportBundleInfo,
  ExportResult,
  PbfEntry,
  PbfGcResult,
  ScenarioInfo,
  ScenarioContent,
  CityConfigRaw,
  RuleCatalog,
  RuleDecisionResponse,
  ValidationResult,
  AnalyzeResult,
  EffectiveConfigResult,
  TerseDecisionDoc,
  DestinationCatalog,
  EffectiveDestination,
  ScenarioDestinationsBody,
  CityDestinationFilterResponse,
  CityDestinationFilterBody,
} from './types'

export interface RunRequest {
  run_name?: string
  from_stage?: string
  until_stage?: string
  // Launch-time copy of a prior run's scenario/--set/dataset selection
  // (content-addressed model; no stored base_run_id edge — design-review D3/D5).
  like_run_id?: string
  // Run launcher (Phase 30g): appended scenario layers, one-off scalar --set
  // overrides, and a per-run dataset override.
  scenarios?: string[]
  set_overrides?: Record<string, string>
  dataset?: string
}

export interface RunStartResponse {
  run_id: string
}

export interface CityCreate {
  name: string
  country: string
  region?: string
  tag?: string
  fips?: string
  template_slug?: string
  skip_geo_validation?: boolean
}

export interface RunLogLine { level: string; msg: string; stage?: string | null }
export interface WorkspaceSetDatasetRequest { dataset_id: string }
export interface WorkspaceSetParamsRequest { params: Record<string, Record<string, unknown>> }
export interface TagsRequest { tags: string[] }
export interface AcquireRequest { type: 'all' | 'geo' | 'census' | 'lodes'; fresh_osm?: boolean; name?: string; tags?: string[] }
export interface AcquireJobResponse { job_id: string }
export interface ManualAcquireRequest {
  pbf?: string | null
  boundary?: string | null
  census?: string | null
  lodes_main?: string | null
  lodes_aux?: string | null
  pbf_is_clipped?: boolean
  name?: string
  tags?: string[]
}

const BASE = import.meta.env.VITE_API_BASE ?? ''

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init)
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    let message = `${res.status} ${text}`
    try {
      const parsed = JSON.parse(text)
      if (parsed?.detail) message = String(parsed.detail)
    } catch { /* not JSON */ }
    throw new Error(message)
  }
  if (res.status === 204 || res.headers.get('content-length') === '0') {
    return undefined as T
  }
  return res.json() as Promise<T>
}

// ── Status ────────────────────────────────────────────────────────────────────

export async function fetchStatus(): Promise<{ project_root: string }> {
  return req<{ project_root: string }>('/api/status')
}

// ── Cities ────────────────────────────────────────────────────────────────────

export async function fetchCities(): Promise<CityInfo[]> {
  return req<CityInfo[]>('/api/cities')
}

export async function fetchCity(slug: string): Promise<CityInfo> {
  return req<CityInfo>(`/api/cities/${slug}`)
}

export async function deleteCity(slug: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}`, { method: 'DELETE' })
}

export async function createCity(body: CityCreate): Promise<CityInfo> {
  return req<CityInfo>('/api/cities', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function fetchTemplates(): Promise<
  { slug: string; name: string; country: string; region: string | null }[]
> {
  return req('/api/templates')
}

// ── DAG ───────────────────────────────────────────────────────────────────────

export async function fetchDag(slug: string): Promise<DagResponse> {
  return req<DagResponse>(`/api/cities/${slug}/dag`)
}

// ── Runs ──────────────────────────────────────────────────────────────────────

export async function fetchCityRuns(
  slug: string,
  opts?: { dataset_id?: string; pipeline_version?: string; status?: string; tag?: string },
): Promise<RunSummary[]> {
  const params = new URLSearchParams()
  if (opts?.dataset_id) params.set('dataset_id', opts.dataset_id)
  if (opts?.pipeline_version) params.set('pipeline_version', opts.pipeline_version)
  if (opts?.status) params.set('status', opts.status)
  if (opts?.tag) params.set('tag', opts.tag)
  const qs = params.toString()
  return req<RunSummary[]>(`/api/cities/${slug}/runs${qs ? `?${qs}` : ''}`)
}

export async function fetchRunManifest(slug: string, runId: string): Promise<RunManifest> {
  return req<RunManifest>(`/api/cities/${slug}/runs/${runId}`)
}

export async function fetchRunStages(slug: string, runId: string): Promise<ComputedStage[]> {
  return req<ComputedStage[]>(`/api/cities/${slug}/runs/${runId}/stages`)
}

export async function fetchRunLog(slug: string, runId: string): Promise<{ lines: RunLogLine[] }> {
  return req<{ lines: RunLogLine[] }>(`/api/cities/${slug}/runs/${runId}/log`)
}

export async function startRun(slug: string, body: RunRequest): Promise<RunStartResponse> {
  return req<RunStartResponse>(`/api/cities/${slug}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function stopRun(slug: string, runId: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/runs/${runId}/stop`, { method: 'POST' })
}

export async function protectRun(slug: string, runId: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/runs/${runId}/protect`, { method: 'POST' })
}

export async function unprotectRun(slug: string, runId: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/runs/${runId}/protect`, { method: 'DELETE' })
}

export async function tagRun(slug: string, runId: string, tags: string[]): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/runs/${runId}/tags`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags }),
  })
}

export async function deleteRun(slug: string, runId: string): Promise<DeletionSummary> {
  return req<DeletionSummary>(`/api/cities/${slug}/runs/${runId}`, { method: 'DELETE' })
}

export async function planRun(slug: string, body: RunRequest): Promise<RunPlan> {
  return req<RunPlan>(`/api/cities/${slug}/run/plan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function compareRuns(
  citySlug: string,
  runA: string,
  runB: string,
): Promise<RunComparison> {
  const params = new URLSearchParams({ run_a: runA, run_b: runB })
  return req<RunComparison>(`/api/cities/${citySlug}/runs/compare?${params}`)
}

export async function fetchSpatialDelta(
  citySlug: string,
  runA: string,
  runB: string,
): Promise<SpatialDeltaFeatureCollection> {
  const params = new URLSearchParams({ run_a: runA, run_b: runB })
  return req<SpatialDeltaFeatureCollection>(`/api/cities/${citySlug}/runs/compare/spatial?${params}`)
}

export function subscribeToAcquire(
  slug: string,
  jobId: string,
  onEvent: (event: import('./types').AcquireEvent) => void,
  onError: () => void,
): () => void {
  const es = new EventSource(
    `${BASE}/api/cities/${slug}/acquire/stream?slug=${slug}&job_id=${jobId}`
  )
  es.onmessage = (e) => {
    try { onEvent(JSON.parse(e.data)) } catch { /* ignore */ }
  }
  es.onerror = onError
  return () => es.close()
}

// ── Workspace ─────────────────────────────────────────────────────────────────

export async function fetchWorkspace(slug: string): Promise<WorkspaceResponse> {
  return req<WorkspaceResponse>(`/api/cities/${slug}/workspace`)
}


export async function fetchWorkspaceParamsSchema(slug: string): Promise<WorkspaceParamsSchemaResponse> {
  return req<WorkspaceParamsSchemaResponse>(`/api/cities/${slug}/workspace/params-schema`)
}

export async function setWorkspaceDataset(slug: string, datasetId: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/workspace/dataset`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ dataset_id: datasetId }),
  })
}

export async function setWorkspaceParams(
  slug: string,
  params: Record<string, Record<string, unknown>>,
): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/workspace/params`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ params }),
  })
}

export async function resetWorkspace(slug: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/workspace/reset`, { method: 'POST' })
}


// ── Datasets ──────────────────────────────────────────────────────────────────

export async function fetchDatasets(slug: string): Promise<DatasetResponse[]> {
  return req<DatasetResponse[]>(`/api/cities/${slug}/datasets`)
}

export async function fetchDataset(datasetId: string, citySlug: string): Promise<DatasetResponse> {
  return req<DatasetResponse>(`/api/datasets/${datasetId}?city_slug=${encodeURIComponent(citySlug)}`)
}

export async function protectDataset(datasetId: string, citySlug: string): Promise<void> {
  await req<unknown>(`/api/datasets/${datasetId}/protect?city_slug=${encodeURIComponent(citySlug)}`, { method: 'POST' })
}

export async function unprotectDataset(datasetId: string, citySlug: string): Promise<void> {
  await req<unknown>(`/api/datasets/${datasetId}/protect?city_slug=${encodeURIComponent(citySlug)}`, { method: 'DELETE' })
}

export async function renameDataset(datasetId: string, name: string, citySlug: string): Promise<void> {
  await req<unknown>(`/api/datasets/${datasetId}/name?city_slug=${encodeURIComponent(citySlug)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
}

export async function tagDataset(datasetId: string, tags: string[], citySlug: string): Promise<void> {
  await req<unknown>(`/api/datasets/${datasetId}/tags?city_slug=${encodeURIComponent(citySlug)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags }),
  })
}

export async function deleteDataset(datasetId: string, citySlug: string): Promise<DeletionSummary> {
  return req<DeletionSummary>(`/api/datasets/${datasetId}?city_slug=${encodeURIComponent(citySlug)}`, { method: 'DELETE' })
}

export async function fetchDatasetRuns(datasetId: string, citySlug: string): Promise<RunManifest[]> {
  return req<RunManifest[]>(`/api/datasets/${datasetId}/runs?city_slug=${encodeURIComponent(citySlug)}`)
}

// ── Acquire ───────────────────────────────────────────────────────────────────

export async function fetchAcquireStatus(slug: string): Promise<{ running: boolean; job_id: string | null }> {
  return req(`/api/cities/${slug}/acquire/status`)
}

export async function startAcquire(slug: string, body: AcquireRequest): Promise<AcquireJobResponse> {
  return req<AcquireJobResponse>(`/api/cities/${slug}/acquire`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function startManualAcquire(
  slug: string,
  body: ManualAcquireRequest,
): Promise<AcquireJobResponse> {
  return req<AcquireJobResponse>(`/api/cities/${slug}/acquire/manual`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ── Run name ──────────────────────────────────────────────────────────────────

export async function fetchSuggestedName(slug: string): Promise<string> {
  const { name } = await req<{ name: string }>(`/api/cities/${slug}/run/suggest-name`)
  return name
}

export async function checkRunName(slug: string, name: string): Promise<{ available: boolean }> {
  const params = new URLSearchParams({ name })
  return req<{ available: boolean }>(`/api/cities/${slug}/runs/check-name?${params}`)
}

export async function renameRun(slug: string, runId: string, name: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/runs/${runId}/name`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
}

// ── Stage provenance ──────────────────────────────────────────────────────────

export async function fetchStageRuns(
  citySlug: string,
  hash: string,
): Promise<{ run_id: string; name: string; status: string; created_at: string }[]> {
  return req(`/api/stages/${hash}/runs?city_slug=${citySlug}`)
}

// ── Validation ────────────────────────────────────────────────────────────────

export async function runValidation(slug: string, stage: string): Promise<ValidationReport> {
  return req<ValidationReport>(`/api/validate/${slug}/${stage}`, { method: 'POST' })
}

// ── Stages / versions ─────────────────────────────────────────────────────────

export async function fetchStageVersions(
  slug: string,
  stage: string,
): Promise<StageVersionsResponse> {
  return req<StageVersionsResponse>(`/api/cities/${slug}/stages/${stage}/versions`)
}

// ── Stages (old-style summary, used for run view compatibility) ───────────────

export async function fetchRunStageMeta(
  slug: string,
  runId: string,
  stage: string,
): Promise<import('./types').RunStageMeta> {
  return req(`/api/cities/${slug}/runs/${runId}/stages/${stage}`)
}

// ── Results ───────────────────────────────────────────────────────────────────

export async function fetchResults(
  slug: string,
  filename: string,
  runId?: string,
): Promise<Response> {
  const params = runId ? `?run_id=${encodeURIComponent(runId)}` : ''
  const res = await fetch(`${BASE}/api/cities/${slug}/results/${filename}${params}`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res
}

// ── Stage list (for run flow dropdowns) ──────────────────────────────────────

export async function fetchStages(): Promise<{ name: string; description: string }[]> {
  return req('/api/stages')
}

// ── Maintenance ───────────────────────────────────────────────────────────────

export async function loadConfigTemplate(slug: string, stage: string, folder: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/config/load-template`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ stage, folder }),
  })
}

export async function importConfigDefaults(
  slug: string,
): Promise<{ updated: string[]; diffs: Record<string, unknown> }> {
  return req(`/api/cities/${slug}/config/import-defaults`, { method: 'POST' })
}


// ── Export (Phase 29e) ──────────────────────────────────────────────────────

export async function listExportTargets(slug: string): Promise<ExportTargetInfo[]> {
  return req(`/api/cities/${slug}/export/targets`)
}

export async function listExportBundles(slug: string): Promise<ExportBundleInfo[]> {
  return req(`/api/cities/${slug}/export/bundles`)
}

export async function exportTarget(
  slug: string, body: { name: string; format: string; run_id?: string },
): Promise<ExportResult> {
  return req(`/api/cities/${slug}/export/target`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

export async function exportBundle(
  slug: string, body: { name: string; run_id?: string; variant?: string },
): Promise<ExportResult> {
  return req(`/api/cities/${slug}/export/bundle`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

export function exportDownloadUrl(slug: string, path: string): string {
  return `${BASE}/api/cities/${slug}/export/download?path=${encodeURIComponent(path)}`
}

// ── PBF cache (project-global, Phase 29e) ───────────────────────────────────

export async function listPbf(): Promise<PbfEntry[]> {
  return req('/api/pbf')
}

export async function gcPbf(
  body: { dry_run: boolean; region?: string; country?: string },
): Promise<PbfGcResult> {
  return req('/api/pbf/gc', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

export async function downloadPbf(
  body: { region: string; country: string; force?: boolean },
): Promise<PbfEntry> {
  return req('/api/pbf/download', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

// ── Scenarios (Phase 29e) ───────────────────────────────────────────────────

export async function listScenarios(): Promise<ScenarioInfo[]> {
  return req('/api/scenarios')
}

export async function getScenario(name: string): Promise<ScenarioContent> {
  return req(`/api/scenarios/${encodeURIComponent(name)}`)
}

export async function applyScenario(slug: string, name: string): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/scenarios/apply`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
  })
}

export async function saveScenario(slug: string, name: string, complete = true): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/scenarios/save`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, complete }),
  })
}

export async function deleteScenario(name: string): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(name)}`, { method: 'DELETE' })
}


// ── Phase 30g/35j — city config (single scenario) ────────────────────────────

export async function fetchCityConfig(slug: string): Promise<CityConfigRaw> {
  return req<CityConfigRaw>(`/api/cities/${slug}/city-config`)
}

export async function setCityScenario(slug: string, scenario: string | null): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/city-config/scenario`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario }),
  })
}

// ── Phase 30g — scenario library CRUD ────────────────────────────────────────

export async function createScenario(
  body: { name: string; content?: string; description?: string; base?: string },
): Promise<ScenarioContent> {
  return req<ScenarioContent>('/api/scenarios', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function editScenario(name: string, content: string): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(name)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
}

export async function saveScenarioRuleset(
  name: string, ruleset: string, decision: TerseDecisionDoc,
): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(name)}/rules/${ruleset}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision }),
  })
}

// ── Phase 30g — DSL rule-builder ─────────────────────────────────────────────

export async function fetchRuleCatalog(ruleset: string): Promise<RuleCatalog> {
  return req<RuleCatalog>(`/api/rules/catalog/${ruleset}`)
}

export async function fetchRuleDecision(scenario: string, ruleset: string): Promise<RuleDecisionResponse> {
  return req<RuleDecisionResponse>(
    `/api/scenarios/${encodeURIComponent(scenario)}/rules/${ruleset}/decision`,
  )
}

export async function validateDecision(ruleset: string, decision: TerseDecisionDoc): Promise<ValidationResult> {
  return req<ValidationResult>(`/api/rules/${ruleset}/validate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision }),
  })
}

export async function analyzeDecision(
  ruleset: string, decision: TerseDecisionDoc, output?: string,
): Promise<AnalyzeResult> {
  return req<AnalyzeResult>(`/api/rules/${ruleset}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, output: output ?? null }),
  })
}

// ── Phase 30g — run launcher effective-config preview ────────────────────────

export async function fetchEffectiveConfig(
  slug: string,
  body: { scenarios?: string[]; set_overrides?: Record<string, string>; dataset?: string },
): Promise<EffectiveConfigResult> {
  return req<EffectiveConfigResult>(`/api/cities/${slug}/config/effective`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ── Phase 33b — destinations ─────────────────────────────────────────────────

export async function listDestinationCatalogs(): Promise<DestinationCatalog[]> {
  return req<DestinationCatalog[]>(`/api/destinations/catalogs`)
}

export async function listCityDestinationCatalogs(slug: string): Promise<DestinationCatalog[]> {
  return req<DestinationCatalog[]>(`/api/cities/${slug}/destinations/catalogs`)
}

export async function getEffectiveDestinations(slug: string): Promise<EffectiveDestination[]> {
  return req<EffectiveDestination[]>(`/api/cities/${slug}/destinations/effective`)
}

export async function setScenarioDestinations(
  slug: string, name: string, body: ScenarioDestinationsBody,
): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/scenarios/${encodeURIComponent(name)}/destinations`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function getCityDestinationFilter(slug: string): Promise<CityDestinationFilterResponse> {
  return req<CityDestinationFilterResponse>(`/api/cities/${slug}/city-config/destinations`)
}

export async function setCityDestinationFilter(
  slug: string, body: CityDestinationFilterBody,
): Promise<void> {
  await req<unknown>(`/api/cities/${slug}/city-config/destinations`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ── Phase 33c — attributes ──────────────────────────────────────────────────────

export async function getScenarioAttributes(scenarioName: string): Promise<import('./types').ScenarioAttributeInfo[]> {
  return req<import('./types').ScenarioAttributeInfo[]>(`/api/scenarios/${encodeURIComponent(scenarioName)}/attributes`)
}

export async function getScenarioAttributesEffective(
  scenarioName: string,
): Promise<import('./types').ScenarioAttributesEffectiveResponse> {
  return req<import('./types').ScenarioAttributesEffectiveResponse>(
    `/api/scenarios/${encodeURIComponent(scenarioName)}/attributes/effective`,
  )
}

export async function addScenarioAttribute(scenarioName: string, body: import('./types').AttributeBody): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(scenarioName)}/attributes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function updateScenarioAttribute(scenarioName: string, featName: string, body: import('./types').AttributeBody): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(scenarioName)}/attributes/${encodeURIComponent(featName)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function deleteScenarioAttribute(scenarioName: string, featName: string): Promise<void> {
  await req<unknown>(`/api/scenarios/${encodeURIComponent(scenarioName)}/attributes/${encodeURIComponent(featName)}`, {
    method: 'DELETE',
  })
}

export async function getCityAttributes(slug: string): Promise<import('./types').EffectiveAttributeInfo[]> {
  return req<import('./types').EffectiveAttributeInfo[]>(`/api/cities/${slug}/attributes`)
}

// ── Phase 34l — scenario editor (top-level, no city slug) ─────────────────────

export async function getScenarioConfig(
  name: string,
): Promise<import('./types').ScenarioConfigResponse> {
  return req(`/api/scenarios/${encodeURIComponent(name)}/config`)
}

export async function putScenarioConfig(
  name: string, body: import('./types').ScenarioConfigPut,
): Promise<void> {
  await req(`/api/scenarios/${encodeURIComponent(name)}/config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ── Phase 34n — city config overrides (structured editors) ───────────────────

export async function getCityConfigStructured(
  slug: string,
): Promise<import('./types').ScenarioConfigResponse> {
  return req(`/api/cities/${slug}/city-config/config`)
}

export async function putCityConfigStructured(
  slug: string, body: import('./types').ScenarioConfigPut,
): Promise<void> {
  await req(`/api/cities/${slug}/city-config/config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function getScenarioDestinationsTop(
  name: string,
): Promise<import('./types').ScenarioDestinationsResponse> {
  return req(`/api/scenarios/${encodeURIComponent(name)}/destinations`)
}

export async function setScenarioDestinationsTop(
  name: string, body: ScenarioDestinationsBody,
): Promise<void> {
  await req(`/api/scenarios/${encodeURIComponent(name)}/destinations`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function getScenarioRaw(name: string): Promise<ScenarioContent> {
  return req(`/api/scenarios/${encodeURIComponent(name)}/raw`)
}

export async function putScenarioRaw(name: string, content: string): Promise<void> {
  await req(`/api/scenarios/${encodeURIComponent(name)}/raw`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
}

// ── Phase 35a — destination catalog authoring ────────────────────────────────

export async function getDestinationCatalogForEdit(
  name: string,
): Promise<import('./types').CatalogDetail> {
  return req(`/api/destinations/catalog/${encodeURIComponent(name)}/edit`)
}

export async function createDestinationCatalog(
  body: import('./types').CatalogWriteBody,
): Promise<{ name: string }> {
  return req(`/api/destinations/catalogs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function updateDestinationCatalog(
  name: string, body: import('./types').CatalogWriteBody,
): Promise<void> {
  await req(`/api/destinations/catalog/${encodeURIComponent(name)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function deleteDestinationCatalog(name: string): Promise<void> {
  await req(`/api/destinations/catalog/${encodeURIComponent(name)}`, { method: 'DELETE' })
}
