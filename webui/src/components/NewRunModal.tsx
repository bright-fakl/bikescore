import { useEffect, useState } from 'react'
import {
  fetchCityRuns, planRun, startRun, fetchStages, listScenarios, fetchDatasets,
  fetchEffectiveConfig, fetchSuggestedName, checkRunName,
} from '../api/client'
import type {
  RunSummary, StagePlan, ScenarioInfo, DatasetResponse, EffectiveConfigResult,
} from '../api/types'

type Step = 'base' | 'options' | 'plan' | 'name'
const STEPS: Step[] = ['base', 'options', 'plan', 'name']
const STEP_LABELS: Record<Step, string> = {
  base: '1. Start from',
  options: '2. Config',
  plan: '3. Preview',
  name: '4. Name',
}

const ACTION_BADGE: Record<string, string> = {
  compute: 'bg-blue-800 text-blue-200',
  reuse: 'bg-gray-700 text-gray-300',
  skip: 'bg-gray-800 text-gray-500',
}

interface Props {
  slug: string
  hasDataset?: boolean
  onClose: () => void
  onStarted: (runId: string) => void
  initialFromStage?: string
  initialLikeRunId?: string
}

interface SetRow { key: string; value: string }

export default function NewRunModal({ slug, hasDataset = true, onClose, onStarted, initialFromStage, initialLikeRunId }: Props) {
  const [step, setStep] = useState<Step>(initialFromStage ? 'options' : 'base')
  const [existingRuns, setExistingRuns] = useState<RunSummary[]>([])
  const [stageNames, setStageNames] = useState<string[]>([])
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [datasets, setDatasets] = useState<DatasetResponse[]>([])

  const [likeRunId, setLikeRunId] = useState<string>(initialLikeRunId ?? '')
  const [selectedScenarios, setSelectedScenarios] = useState<string[]>([])
  const [setRows, setSetRows] = useState<SetRow[]>([])
  const [dataset, setDataset] = useState<string>('')
  const [fromStage, setFromStage] = useState(initialFromStage ?? '')
  const [untilStage, setUntilStage] = useState('')

  const [plan, setPlan] = useState<StagePlan[] | null>(null)
  const [effective, setEffective] = useState<EffectiveConfigResult | null>(null)
  const [planLoading, setPlanLoading] = useState(false)
  const [planError, setPlanError] = useState<string | null>(null)
  const [runName, setRunName] = useState('')
  const [nameError, setNameError] = useState<string | null>(null)
  const [nameChecking, setNameChecking] = useState(false)
  const [starting, setStarting] = useState(false)
  const [startError, setStartError] = useState<string | null>(null)

  useEffect(() => {
    fetchCityRuns(slug).then(setExistingRuns).catch(() => {})
    fetchStages().then(s => setStageNames(s.map(x => x.name))).catch(() => {})
    listScenarios().then(setScenarios).catch(() => {})
    fetchDatasets(slug).then(setDatasets).catch(() => {})
  }, [slug])

  function requestBody() {
    const set_overrides: Record<string, string> = {}
    for (const r of setRows) if (r.key.trim()) set_overrides[r.key.trim()] = r.value
    return {
      from_stage: fromStage || undefined,
      until_stage: untilStage || undefined,
      like_run_id: likeRunId || undefined,
      scenarios: selectedScenarios.length ? selectedScenarios : undefined,
      set_overrides: Object.keys(set_overrides).length ? set_overrides : undefined,
      dataset: dataset || undefined,
    }
  }

  async function loadPreview() {
    setPlanLoading(true)
    setPlanError(null)
    try {
      const body = requestBody()
      const [p, eff] = await Promise.all([
        planRun(slug, body),
        fetchEffectiveConfig(slug, {
          scenarios: body.scenarios,
          set_overrides: body.set_overrides,
          dataset: body.dataset,
        }).catch(() => null),
      ])
      setPlan(p.stages)
      setEffective(eff)
    } catch (e) {
      setPlanError(String(e))
    } finally {
      setPlanLoading(false)
    }
  }

  useEffect(() => {
    if (step !== 'name') return
    if (runName === '') {
      fetchSuggestedName(slug).then(name => {
        setRunName(name)
        setNameError(null)
      }).catch(() => {})
    }
  }, [step])

  async function checkName(name: string) {
    if (!name.trim()) { setNameError(null); return }
    setNameChecking(true)
    try {
      const { available } = await checkRunName(slug, name.trim())
      setNameError(available ? null : 'This name is already taken — choose another.')
    } catch {
      setNameError(null)
    } finally {
      setNameChecking(false)
    }
  }

  async function handleStart() {
    setStarting(true)
    setStartError(null)
    try {
      const { run_id } = await startRun(slug, { run_name: runName.trim() || undefined, ...requestBody() })
      onStarted(run_id)
    } catch (e) {
      setStartError(String(e))
      setStarting(false)
    }
  }

  const stepIdx = STEPS.indexOf(step)
  const canNext = (): boolean => {
    if (step === 'plan') return plan !== null
    return true
  }

  function next() {
    const nx = STEPS[stepIdx + 1]
    if (nx === 'plan' && plan === null) { loadPreview().then(() => setStep('plan')); return }
    if (nx) setStep(nx)
  }

  function toggleScenario(name: string) {
    // A run resolves from one scenario (Phase 35j); selecting one replaces the
    // city's scenario for this run. Clicking the selected one clears the override.
    setSelectedScenarios(prev => prev.includes(name) ? [] : [name])
    setPlan(null)
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-gray-900 border border-gray-700 rounded-xl w-[640px] max-h-[85vh] flex flex-col" onClick={e => e.stopPropagation()}>
        <div className="px-6 py-4 border-b border-gray-800 flex items-center justify-between">
          <div className="font-bold text-white text-lg">New Run</div>
          <button onClick={onClose} className="text-gray-500 hover:text-white">✕</button>
        </div>

        {!hasDataset ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
            <div className="text-4xl mb-4">📂</div>
            <h3 className="text-white font-semibold mb-2">No dataset acquired yet</h3>
            <p className="text-gray-400 text-sm mb-6 max-w-xs">
              You need source data before running the pipeline. Use <strong className="text-gray-200">Acquire Data</strong> first.
            </p>
            <button onClick={onClose} className="px-4 py-2 text-sm bg-gray-700 hover:bg-gray-600 text-white rounded">Close</button>
          </div>
        ) : (
          <>
            <div className="flex border-b border-gray-800 px-6">
              {STEPS.map((s, i) => (
                <button key={s} onClick={() => { if (i <= stepIdx) setStep(s) }}
                  className={`flex-1 py-2.5 text-xs text-center border-b-2 ${s === step ? 'border-blue-500 text-white' : i < stepIdx ? 'border-gray-600 text-gray-400 hover:text-gray-300' : 'border-transparent text-gray-600'}`}>
                  {STEP_LABELS[s]}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto p-6">
              {step === 'base' && (
                <div className="space-y-3">
                  <div className="text-sm text-gray-400">
                    Copy a prior run's config, or start fresh. Cached stages are always
                    reused automatically (content-addressed) — this only seeds config.
                  </div>
                  <div className="space-y-2">
                    <button onClick={() => setLikeRunId('')}
                      className={`w-full text-left px-3 py-2 rounded border text-sm ${likeRunId === '' ? 'border-blue-500 bg-blue-900/20 text-white' : 'border-gray-700 text-gray-400 hover:border-gray-500'}`}>
                      Start fresh (default config)
                    </button>
                    {existingRuns.filter(r => r.status === 'complete' || r.status === 'completed').slice(0, 10).map(r => (
                      <button key={r.run_id} onClick={() => setLikeRunId(r.run_id)}
                        className={`w-full text-left px-3 py-2 rounded border text-sm ${likeRunId === r.run_id ? 'border-blue-500 bg-blue-900/20 text-white' : 'border-gray-700 text-gray-400 hover:border-gray-500'}`}>
                        {r.run_name || r.run_id.slice(0, 8)}
                        <span className="text-gray-600 text-xs ml-2">{new Date(r.started_at).toLocaleDateString()}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {step === 'options' && (
                <div className="space-y-5">
                  {/* Scenario layers */}
                  <div>
                    <div className="text-xs text-gray-500 mb-1.5">Run with scenario (replaces the city's for this run)</div>
                    <div className="flex flex-wrap gap-1.5">
                      {scenarios.map(s => (
                        <button key={s.name} onClick={() => toggleScenario(s.name)}
                          className={`px-2 py-1 text-xs rounded border ${selectedScenarios.includes(s.name) ? 'border-blue-500 bg-blue-900/30 text-blue-200' : 'border-gray-700 text-gray-400 hover:border-gray-500'}`}>
                          {s.name}{s.default ? ' ★' : ''}
                        </button>
                      ))}
                      {scenarios.length === 0 && <span className="text-xs text-gray-600">No scenarios.</span>}
                    </div>
                  </div>

                  {/* --set overrides */}
                  <div>
                    <div className="flex items-center mb-1.5">
                      <span className="text-xs text-gray-500">One-off overrides (--set)</span>
                      <button onClick={() => { setSetRows([...setRows, { key: '', value: '' }]); setPlan(null) }} className="ml-auto text-xs text-gray-400 hover:text-white">+ add</button>
                    </div>
                    <div className="space-y-1.5">
                      {setRows.map((r, i) => (
                        <div key={i} className="flex items-center gap-1.5">
                          <input aria-label={`set-key-${i}`} className="flex-1 bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono" placeholder="imputation.city_default_speed" value={r.key} onChange={e => { const n = [...setRows]; n[i] = { ...n[i], key: e.target.value }; setSetRows(n); setPlan(null) }} />
                          <span className="text-gray-600 text-xs">=</span>
                          <input aria-label={`set-value-${i}`} className="w-24 bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono" placeholder="25" value={r.value} onChange={e => { const n = [...setRows]; n[i] = { ...n[i], value: e.target.value }; setSetRows(n); setPlan(null) }} />
                          <button onClick={() => { setSetRows(setRows.filter((_, j) => j !== i)); setPlan(null) }} className="text-xs text-gray-600 hover:text-red-400">×</button>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Dataset + window */}
                  <div className="grid grid-cols-2 gap-4">
                    <label className="block">
                      <span className="text-xs text-gray-500 mb-1 block">Dataset override</span>
                      <select className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-sm text-white" value={dataset} onChange={e => { setDataset(e.target.value); setPlan(null) }}>
                        <option value="">— city default —</option>
                        {datasets.map(d => <option key={d.dataset_id} value={d.dataset_id}>{d.name || d.dataset_id.slice(0, 12)}</option>)}
                      </select>
                    </label>
                    <div />
                    <label className="block">
                      <span className="text-xs text-gray-500 mb-1 block">From stage</span>
                      <select className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-sm text-white" value={fromStage} onChange={e => { setFromStage(e.target.value); setPlan(null) }}>
                        <option value="">— start —</option>
                        {stageNames.map(s => <option key={s} value={s}>{s}</option>)}
                      </select>
                    </label>
                    <label className="block">
                      <span className="text-xs text-gray-500 mb-1 block">Until stage</span>
                      <select className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-sm text-white" value={untilStage} onChange={e => { setUntilStage(e.target.value); setPlan(null) }}>
                        <option value="">— end —</option>
                        {stageNames.map(s => <option key={s} value={s}>{s}</option>)}
                      </select>
                    </label>
                  </div>
                </div>
              )}

              {step === 'plan' && (
                <div className="space-y-4">
                  {planLoading && <div className="text-gray-500 text-sm">Loading preview…</div>}
                  {planError && <div className="text-red-400 text-sm">{planError}</div>}
                  {effective && (
                    <div>
                      <div className="text-xs text-gray-500 mb-1.5">Effective config (provenance)</div>
                      <div className="bg-gray-800/60 rounded p-2 max-h-32 overflow-auto space-y-0.5">
                        {Object.keys(effective.provenance).length === 0 && <div className="text-xs text-gray-600">All defaults.</div>}
                        {Object.entries(effective.provenance).map(([k, v]) => (
                          <div key={k} className="flex justify-between text-[11px]">
                            <span className="font-mono text-gray-400">{k}</span>
                            <span className="text-gray-500">{v}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {plan && (
                    <div>
                      <div className="text-xs text-gray-500 mb-1.5">Execution plan</div>
                      <div className="space-y-1">
                        {plan.map(s => (
                          <div key={s.stage_name} className="flex items-center justify-between text-xs py-1 border-b border-gray-800/50">
                            <span className="font-mono text-gray-300">{s.stage_name}</span>
                            <div className="flex items-center gap-2">
                              <span className="text-gray-600 text-[10px]">{s.reason}</span>
                              <span className={`px-1.5 py-0.5 rounded text-[10px] ${ACTION_BADGE[s.action] ?? 'bg-gray-700 text-gray-400'}`}>{s.action}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                      <button onClick={loadPreview} disabled={planLoading} className="mt-2 text-xs text-gray-500 hover:text-gray-300">Refresh</button>
                    </div>
                  )}
                </div>
              )}

              {step === 'name' && (
                <div className="space-y-4">
                  <div className="text-sm text-gray-400">Name this run, or leave blank for an auto-generated name.</div>
                  <div className="relative">
                    <input autoFocus className={`w-full bg-gray-800 border rounded px-3 py-2 text-white focus:outline-none ${nameError ? 'border-red-500 focus:border-red-400' : 'border-gray-700 focus:border-blue-500'}`}
                      placeholder="e.g. scenic-amber-falcon" value={runName}
                      onChange={e => { setRunName(e.target.value); setNameError(null) }}
                      onBlur={e => checkName(e.target.value)}
                      onKeyDown={e => { if (e.key === 'Enter' && !nameError && !nameChecking && !starting) handleStart() }} />
                    {nameChecking && (
                      <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 text-xs">checking…</span>
                    )}
                  </div>
                  {nameError && <div className="text-red-400 text-sm">{nameError}</div>}
                  {startError && <div className="text-red-400 text-sm">{startError}</div>}
                </div>
              )}

            </div>

            <div className="px-6 py-4 border-t border-gray-800 flex items-center justify-between">
              <button onClick={() => stepIdx > 0 ? setStep(STEPS[stepIdx - 1]) : onClose()} className="px-4 py-2 text-sm text-gray-400 hover:text-white">
                {stepIdx === 0 ? 'Cancel' : 'Back'}
              </button>
              {step !== 'name' ? (
                <button onClick={next} disabled={!canNext() || planLoading} className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40">
                  {step === 'options' ? 'Preview →' : 'Next →'}
                </button>
              ) : (
                <button onClick={handleStart} disabled={starting || !!nameError || nameChecking} className="px-5 py-2 text-sm bg-green-600 hover:bg-green-500 text-white rounded disabled:opacity-40">
                  {starting ? 'Starting…' : 'Start Run'}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

