import { useEffect, useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import {
  fetchCityConfig, setCityScenario, setWorkspaceDataset, fetchDatasets,
  listScenarios, planRun, saveScenario, getCityConfigStructured,
} from '../api/client'
import type {
  CityConfigRaw, DatasetResponse, ScenarioInfo, StagePlan, ScenarioConfigResponse,
} from '../api/types'
import type { SaveTarget } from '../components/config/common'
import CityDestinationsFilter from '../components/CityDestinationsFilter'
import ScalarFieldsEditor from '../components/config/ScalarFieldsEditor'
import VariablesEditor from '../components/config/VariablesEditor'

const ACTION_BADGE: Record<string, string> = {
  compute: 'bg-blue-800 text-blue-200',
  reuse: 'bg-gray-700 text-gray-300',
  skip: 'bg-gray-800 text-gray-500',
}

export default function CityConfigEditor() {
  const { slug = '' } = useParams()
  const navigate = useNavigate()
  const [config, setConfig] = useState<CityConfigRaw | null>(null)
  const [structured, setStructured] = useState<ScenarioConfigResponse | null>(null)
  const [datasets, setDatasets] = useState<DatasetResponse[]>([])
  const [library, setLibrary] = useState<ScenarioInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [plan, setPlan] = useState<StagePlan[] | null>(null)
  const [flattenModal, setFlattenModal] = useState<{ name: string; complete: boolean } | null>(null)

  const target: SaveTarget = { kind: 'city', slug }

  async function load() {
    if (!slug) return
    setLoading(true)
    try {
      const [cfg, structuredCfg, ds, lib] = await Promise.all([
        fetchCityConfig(slug),
        getCityConfigStructured(slug).catch(() => null),
        fetchDatasets(slug).catch(() => []),
        listScenarios().catch(() => []),
      ])
      setConfig(cfg); setStructured(structuredCfg); setDatasets(ds); setLibrary(lib)
    } catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { load() }, [slug])

  async function reloadStructured() {
    try { setStructured(await getCityConfigStructured(slug)) }
    catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  async function chooseScenario(name: string) {
    setSaveError(null)
    try {
      await setCityScenario(slug, name || null)
      setConfig(c => c ? { ...c, base: name || null } : c)
      setPlan(null)
    } catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  async function handleDataset(datasetId: string) {
    setSaveError(null)
    try {
      await setWorkspaceDataset(slug, datasetId)
      setConfig(c => c ? { ...c, dataset: datasetId } : c)
      setPlan(null)
    } catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  async function loadPlan() {
    try { setPlan((await planRun(slug, {})).stages) }
    catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  async function doFlatten() {
    if (!flattenModal?.name.trim()) return
    setSaveError(null)
    try {
      await saveScenario(slug, flattenModal.name.trim(), flattenModal.complete)
      setFlattenModal(null)
      setSaveError(null)
    } catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  if (loading) return <div className="min-h-screen bg-gray-950 flex items-center justify-center text-gray-500">Loading config…</div>
  if (error || !config) return <div className="min-h-screen bg-gray-950 flex items-center justify-center text-red-400">{error ?? 'Failed to load'}</div>

  const declared = structured?.declared ?? {}
  const has = (k: string) => Object.prototype.hasOwnProperty.call(declared, k)

  return (<>
    <div className="min-h-screen bg-gray-950 text-gray-200">
      <div className="border-b border-gray-800 bg-gray-900/50">
        <div className="max-w-5xl mx-auto px-6 py-3">
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            <Link to={`/${slug}`} className="hover:text-gray-300">{slug}</Link>
            <span className="mx-1.5">›</span>
            <span className="text-gray-300">City config</span>
          </div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-white">City Configuration</h1>
            <span className="text-xs text-gray-500">bikescore.yaml</span>
            <div className="ml-auto flex gap-2">
              <button
                onClick={() => setFlattenModal({ name: '', complete: true })}
                className="px-3 py-1.5 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded"
              >
                Save as scenario
              </button>
              <button onClick={() => navigate(`/_/scenarios?city=${slug}`)} className="px-3 py-1.5 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded">Scenario library</button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-6 flex gap-6">
        <div className="flex-1 space-y-4">
          {saveError && <div className="bg-red-900/30 border border-red-700/50 rounded p-3 text-red-300 text-sm">{saveError}</div>}

          {/* Authoring affordance — rules/attributes/destinations live on scenarios */}
          <div className="bg-gray-900/60 border border-gray-800 rounded-lg px-4 py-3 text-xs text-gray-400">
            This page manages a city's <span className="text-gray-200">config overrides</span> and the
            single <span className="text-gray-200">scenario</span> it resolves from. Rules, attributes, and
            destination <span className="text-gray-200">authoring</span>{' '}
            happen on the <Link to="/_/scenarios" className="text-blue-400 hover:text-blue-300 underline">scenario page</Link>.
          </div>

          {/* Dataset */}
          <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
            <div className="font-semibold text-gray-300 mb-3 text-sm">Dataset</div>
            <select
              aria-label="dataset"
              className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white"
              value={config.dataset ?? ''}
              onChange={e => handleDataset(e.target.value)}
            >
              {!config.dataset && <option value="">— none —</option>}
              {datasets.map(d => (
                <option key={d.dataset_id} value={d.dataset_id}>
                  {d.name || d.dataset_id.slice(0, 12)}{d.protected ? ' 🔒' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Scenario — the single source the city resolves from */}
          <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
            <div className="flex items-center mb-3">
              <span className="font-semibold text-gray-300 text-sm">Scenario</span>
              <span className="ml-2 text-xs text-gray-600">the city resolves from one scenario</span>
            </div>
            <select
              aria-label="scenario"
              className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-sm text-white"
              value={config.base ?? ''}
              onChange={e => chooseScenario(e.target.value)}
            >
              <option value="">— none (package defaults) —</option>
              {library.map(s => (
                <option key={s.name} value={s.name}>{s.name}{s.default ? ' (default)' : ''} [{s.source}]</option>
              ))}
            </select>
          </div>

          {/* Config overrides — structured editors against the city override layer */}
          <div className="space-y-3">
            <div className="text-xs text-gray-500">
              City <span className="text-indigo-300">overrides</span> are scalar locale facts and
              user-defined variables; they take last-wins precedence over the scenario. Each
              section saves independently.
            </div>
            {structured ? (<>
              <ScalarFieldsEditor
                target={target} title="Locale facts" domain="city"
                values={structured.effective.city}
                overridden={has('city')}
                onSaved={reloadStructured}
              />
              <VariablesEditor
                target={target}
                variables={structured.effective.variables}
                overridden={has('variables')}
                onSaved={reloadStructured}
                orphans={structured.orphan_variables}
              />
            </>) : (
              <div className="text-xs text-gray-600">Config overrides unavailable.</div>
            )}
          </div>

          {/* Destinations */}
          <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
            <div className="font-semibold text-gray-300 text-sm mb-3">Destinations filter</div>
            <div className="text-xs text-gray-600 mb-3">
              Enable or disable destination types for all runs in this city.
            </div>
            <CityDestinationsFilter slug={slug} />
          </div>
        </div>

        {/* Plan preview */}
        <div className="w-60 shrink-0">
          <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 sticky top-4">
            <div className="font-semibold text-gray-300 text-sm mb-3">Plan preview</div>
            {plan === null ? (
              <button onClick={loadPlan} className="w-full px-3 py-2 text-sm bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">
                Show plan
              </button>
            ) : (
              <div className="space-y-1">
                {plan.map(s => (
                  <div key={s.stage_name} className="flex items-center justify-between text-xs">
                    <span className="font-mono text-gray-400">{s.stage_name}</span>
                    <span className={`px-1.5 py-0.5 rounded text-[10px] ${ACTION_BADGE[s.action] ?? 'bg-gray-700 text-gray-400'}`}>{s.action}</span>
                  </div>
                ))}
                <button onClick={() => setPlan(null)} className="mt-2 text-xs text-gray-600 hover:text-gray-400">Clear</button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>

      {flattenModal !== null && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center p-8 z-50" onClick={() => setFlattenModal(null)}>
          <div className="bg-gray-900 border border-gray-700 rounded max-w-sm w-full p-4 space-y-3" onClick={e => e.stopPropagation()}>
            <div className="font-semibold text-white">Save as scenario</div>
            <p className="text-xs text-gray-400">Resolves the city's full effective config (scenario + overrides) and saves it as a new user scenario.</p>
            <input
              aria-label="flatten-name"
              className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white font-mono"
              placeholder="scenario-name"
              value={flattenModal.name}
              onChange={e => setFlattenModal({ ...flattenModal, name: e.target.value })}
            />
            <div className="flex items-center gap-3 text-sm">
              <span className="text-gray-400">Type:</span>
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input type="radio" name="flatten-type" checked={flattenModal.complete} onChange={() => setFlattenModal({ ...flattenModal, complete: true })} />
                <span className="text-gray-300">Complete</span>
                <span className="text-xs text-gray-500">(fully frozen)</span>
              </label>
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input type="radio" name="flatten-type" checked={!flattenModal.complete} onChange={() => setFlattenModal({ ...flattenModal, complete: false })} />
                <span className="text-gray-300">Sparse</span>
                <span className="text-xs text-gray-500">(delta only)</span>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setFlattenModal(null)} className="px-3 py-1.5 text-sm text-gray-400 hover:text-white">Cancel</button>
              <button
                onClick={doFlatten}
                disabled={!flattenModal.name.trim()}
                className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
  </>
  )
}
