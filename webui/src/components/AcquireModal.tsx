import { useEffect, useRef, useState } from 'react'
import {
  startAcquire,
  startManualAcquire,
  subscribeToAcquire,
} from '../api/client'
import type { AcquireEvent } from '../api/types'
import LogViewer from './LogViewer'
import type { LogLine } from './LogViewer'
import ProgressBar from './ProgressBar'

type Tab = 'auto' | 'manual'
type AcquireType = 'all' | 'geo' | 'census' | 'lodes'

// Expected step count per acquire type (for progress bar)
const STEP_COUNTS: Record<AcquireType, number> = {
  all: 5,
  geo: 2,
  census: 2,
  lodes: 2,
}

interface StepRow {
  name: string
  status: 'started' | 'done'
}

interface Props {
  slug: string
  onClose: () => void
  onComplete: (datasetId: string) => void
  onJobStarted?: (jobId: string) => void
  existingJobId?: string | null
}

export default function AcquireModal({ slug, onClose, onComplete, onJobStarted, existingJobId }: Props) {
  const [tab, setTab] = useState<Tab>('auto')

  // Auto form state
  const [acquireType, setAcquireType] = useState<AcquireType>('all')
  const [freshOsm, setFreshOsm] = useState(false)

  // Manual form state
  const [pbf, setPbf] = useState('')
  const [boundary, setBoundary] = useState('')
  const [census, setCensus] = useState('')
  const [lodesMain, setLodesMain] = useState('')
  const [lodesAux, setLodesAux] = useState('')
  const [pbfClipped, setPbfClipped] = useState(false)

  // Shared metadata state (set before submission)
  const [dsLabel, setDsLabel] = useState('')
  const [dsTags, setDsTags] = useState('')

  // Progress state
  const [phase, setPhase] = useState<'form' | 'running' | 'done' | 'error'>('form')
  const [steps, setSteps] = useState<StepRow[]>([])
  const [logs, setLogs] = useState<LogLine[]>([])
  const [logsExpanded, setLogsExpanded] = useState(false)
  const [completedDatasetId, setCompletedDatasetId] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const unsubRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    if (existingJobId) {
      setPhase('running')
      setSteps([])
      setLogs([])
      unsubRef.current = subscribeToAcquire(slug, existingJobId, handleEvent, () => {
        if (phase !== 'done') setErrorMsg('SSE connection lost')
      })
    }
    return () => {
      if (unsubRef.current) unsubRef.current()
    }
  }, [])

  function handleEvent(event: AcquireEvent) {
    if (event.type === 'acquire_start') {
      setPhase('running')
    } else if (event.type === 'acquire_step') {
      const name = event.step ?? ''
      const status = event.status ?? 'started'
      setSteps(prev => {
        const existing = prev.findIndex(s => s.name === name)
        if (existing >= 0) {
          const next = [...prev]
          next[existing] = { name, status }
          return next
        }
        return [...prev, { name, status }]
      })
    } else if (event.type === 'acquire_complete') {
      setPhase('done')
      setCompletedDatasetId(event.dataset_id ?? null)
    } else if (event.type === 'acquire_error') {
      setPhase('error')
      setErrorMsg(event.error ?? event.message ?? 'Unknown error')
    }
    // log lines injected alongside events via type='log' — but AcquireEvent
    // union doesn't include 'log'; handle via raw check
    const raw = event as { type: string; level?: string; msg?: string; stage?: string }
    if (raw.type === 'log') {
      setLogs(prev => [
        ...prev,
        {
          ts: Date.now(),
          level: raw.level ?? 'INFO',
          message: raw.msg ?? '',
          stage: raw.stage ?? undefined,
        },
      ])
    }
  }

  async function submitAuto() {
    setSubmitting(true)
    setSubmitError(null)
    try {
      const tags = dsTags.split(',').map(t => t.trim()).filter(Boolean)
      const { job_id } = await startAcquire(slug, { type: acquireType, fresh_osm: freshOsm, name: dsLabel, tags })
      setPhase('running')
      setSteps([])
      setLogs([])
      onJobStarted?.(job_id)
      unsubRef.current = subscribeToAcquire(slug, job_id, handleEvent, () => {
        if (phase !== 'done') setErrorMsg('SSE connection lost')
      })
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : String(e))
    } finally {
      setSubmitting(false)
    }
  }

  async function submitManual() {
    setSubmitting(true)
    setSubmitError(null)
    try {
      const tags = dsTags.split(',').map(t => t.trim()).filter(Boolean)
      const { job_id } = await startManualAcquire(slug, {
        pbf: pbf || null,
        boundary: boundary || null,
        census: census || null,
        lodes_main: lodesMain || null,
        lodes_aux: lodesAux || null,
        pbf_is_clipped: pbfClipped,
        name: dsLabel,
        tags,
      })
      setPhase('running')
      setSteps([])
      setLogs([])
      onJobStarted?.(job_id)
      unsubRef.current = subscribeToAcquire(slug, job_id, handleEvent, () => {
        if (phase !== 'done') setErrorMsg('SSE connection lost')
      })
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : String(e))
    } finally {
      setSubmitting(false)
    }
  }

  function retry() {
    setPhase('form')
    setSteps([])
    setLogs([])
    setErrorMsg(null)
    if (unsubRef.current) {
      unsubRef.current()
      unsubRef.current = null
    }
  }

  const doneCount = steps.filter(s => s.status === 'done').length
  const totalSteps = tab === 'auto' ? STEP_COUNTS[acquireType] : 5
  const progress = steps.length === 0 ? 0 : doneCount / totalSteps

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 border border-gray-700 rounded-lg w-full max-w-lg flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-700">
          <h2 className="text-lg font-semibold text-white">Acquire Data</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-white text-xl leading-none"
          >
            ×
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {phase === 'form' && (
            <>
              {/* Tabs */}
              <div className="flex gap-1 mb-6 border-b border-gray-700">
                {(['auto', 'manual'] as Tab[]).map(t => (
                  <button
                    key={t}
                    onClick={() => setTab(t)}
                    className={`px-4 py-2 text-sm font-medium -mb-px border-b-2 transition-colors ${
                      tab === t
                        ? 'border-blue-500 text-blue-400'
                        : 'border-transparent text-gray-400 hover:text-gray-200'
                    }`}
                  >
                    {t === 'auto' ? 'Automatic' : 'Manual'}
                  </button>
                ))}
              </div>

              {tab === 'auto' && (
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm text-gray-300 mb-2">Acquire type</label>
                    <div className="flex gap-3 flex-wrap">
                      {(['all', 'geo', 'census', 'lodes'] as AcquireType[]).map(t => (
                        <label key={t} className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="radio"
                            name="acquire_type"
                            value={t}
                            checked={acquireType === t}
                            onChange={() => setAcquireType(t)}
                            className="accent-blue-500"
                          />
                          <span className="text-sm text-gray-200 capitalize">{t}</span>
                        </label>
                      ))}
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      {acquireType === 'all' && 'Download OSM, census blocks, and LODES employment data'}
                      {acquireType === 'geo' && 'Download OSM map data only'}
                      {acquireType === 'census' && 'Download census block data only'}
                      {acquireType === 'lodes' && 'Download LODES employment data only'}
                    </p>
                  </div>

                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={freshOsm}
                      onChange={e => setFreshOsm(e.target.checked)}
                      className="accent-blue-500"
                    />
                    <span className="text-sm text-gray-200">Force fresh OSM download</span>
                  </label>
                </div>
              )}

              {tab === 'manual' && (
                <div className="space-y-3">
                  <p className="text-sm text-gray-400">
                    Provide local file paths for any data you already have. Leave blank to skip.
                  </p>
                  {[
                    { label: 'PBF file', value: pbf, set: setPbf, placeholder: '/path/to/city.osm.pbf' },
                    { label: 'Boundary file', value: boundary, set: setBoundary, placeholder: '/path/to/boundary.geojson' },
                    { label: 'Census file', value: census, set: setCensus, placeholder: '/path/to/blocks.geojson' },
                    { label: 'LODES main', value: lodesMain, set: setLodesMain, placeholder: '/path/to/od_main.csv' },
                    { label: 'LODES auxiliary', value: lodesAux, set: setLodesAux, placeholder: '/path/to/od_aux.csv' },
                  ].map(({ label, value, set, placeholder }) => (
                    <div key={label}>
                      <label className="block text-xs text-gray-400 mb-1">{label}</label>
                      <input
                        type="text"
                        value={value}
                        onChange={e => set(e.target.value)}
                        placeholder={placeholder}
                        className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-sm text-gray-200 placeholder-gray-600 focus:outline-none focus:border-blue-500"
                      />
                    </div>
                  ))}
                  <label className="flex items-center gap-2 cursor-pointer mt-1">
                    <input
                      type="checkbox"
                      checked={pbfClipped}
                      onChange={e => setPbfClipped(e.target.checked)}
                      className="accent-blue-500"
                    />
                    <span className="text-sm text-gray-200">PBF is already clipped to boundary</span>
                  </label>
                </div>
              )}

              <div className="mt-5 pt-4 border-t border-gray-700/50 space-y-3">
                <div>
                  <label className="block text-xs text-gray-400 mb-1">Label <span className="text-gray-600">(optional)</span></label>
                  <input
                    type="text"
                    value={dsLabel}
                    onChange={e => setDsLabel(e.target.value)}
                    placeholder="e.g. 2024 Q2 refresh"
                    className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-sm text-gray-200 placeholder-gray-600 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs text-gray-400 mb-1">Tags <span className="text-gray-600">(comma-separated, optional)</span></label>
                  <input
                    type="text"
                    value={dsTags}
                    onChange={e => setDsTags(e.target.value)}
                    placeholder="e.g. baseline, 2024"
                    className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-sm text-gray-200 placeholder-gray-600 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              {submitError && (
                <div className="mt-4 bg-red-900/30 border border-red-700 rounded p-3 text-sm text-red-300">
                  {submitError}
                </div>
              )}
            </>
          )}

          {(phase === 'running' || phase === 'done' || phase === 'error') && (
            <div className="space-y-4">
              {/* Progress bar */}
              {phase === 'running' && (
                <ProgressBar value={progress} className="mb-2" />
              )}

              {/* Step checklist */}
              {steps.length > 0 && (
                <div className="space-y-1">
                  {steps.map(s => (
                    <div key={s.name} className="flex items-center gap-2 text-sm">
                      {s.status === 'done' ? (
                        <span className="text-green-400">✓</span>
                      ) : (
                        <span className="text-yellow-400 animate-pulse">⋯</span>
                      )}
                      <span className={s.status === 'done' ? 'text-gray-300' : 'text-gray-400'}>
                        {s.name}
                      </span>
                    </div>
                  ))}
                  {phase === 'running' && (
                    <div className="flex items-center gap-2 text-sm text-gray-500">
                      <span className="animate-spin inline-block">↻</span>
                      <span>Running…</span>
                    </div>
                  )}
                </div>
              )}
              {steps.length === 0 && phase === 'running' && (
                <div className="text-sm text-gray-400 flex items-center gap-2">
                  <span className="animate-spin inline-block">↻</span>
                  Starting acquisition…
                </div>
              )}

              {/* Success banner */}
              {phase === 'done' && (
                <div className="bg-green-900/30 border border-green-700 rounded p-4">
                  <div className="text-green-300 font-medium mb-1">Acquisition complete</div>
                  {completedDatasetId && (
                    <div className="text-xs text-gray-400">
                      Dataset ID: <span className="font-mono text-gray-200">{completedDatasetId}</span>
                    </div>
                  )}
                </div>
              )}

              {/* Error banner */}
              {phase === 'error' && (
                <div className="bg-red-900/30 border border-red-700 rounded p-4">
                  <div className="text-red-300 font-medium mb-1">Acquisition failed</div>
                  {errorMsg && <div className="text-sm text-red-400">{errorMsg}</div>}
                </div>
              )}

              {/* Log viewer toggle */}
              {logs.length > 0 && (
                <div>
                  <button
                    onClick={() => setLogsExpanded(x => !x)}
                    className="text-xs text-gray-400 hover:text-gray-200 flex items-center gap-1"
                  >
                    <span>{logsExpanded ? '▾' : '▸'}</span>
                    {logsExpanded ? 'Hide' : 'Show'} log ({logs.length} lines)
                  </button>
                  {logsExpanded && (
                    <div className="mt-2 h-48">
                      <LogViewer logs={logs} />
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-gray-700 flex justify-end gap-3">
          {phase === 'form' && (
            <>
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm text-gray-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                onClick={tab === 'auto' ? submitAuto : submitManual}
                disabled={submitting}
                className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded"
              >
                {submitting ? 'Starting…' : 'Start'}
              </button>
            </>
          )}
          {phase === 'running' && (
            <button
              onClick={onClose}
              className="px-4 py-2 text-sm text-gray-300 hover:text-white"
            >
              Close (runs in background)
            </button>
          )}
          {phase === 'done' && (
            <>
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm text-gray-300 hover:text-white"
              >
                Close
              </button>
              <button
                onClick={() => {
                  if (completedDatasetId) onComplete(completedDatasetId)
                  onClose()
                }}
                className="px-4 py-2 text-sm bg-green-700 hover:bg-green-600 text-white rounded"
              >
                Done
              </button>
            </>
          )}
          {phase === 'error' && (
            <>
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm text-gray-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                onClick={retry}
                className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded"
              >
                Retry
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
