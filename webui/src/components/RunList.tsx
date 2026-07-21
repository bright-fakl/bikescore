import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { deleteRun, protectRun, unprotectRun } from '../api/client'
import type { RunSummary } from '../api/types'

const STATUS_OPTS = ['pending', 'running', 'complete', 'failed']

interface Props {
  slug: string
  runs: RunSummary[]
  onRunClick: (runId: string) => void
  onCompare: (runA: string, runB: string) => void
  onRefresh: () => void
  onStartFrom?: (runId: string) => void
}

function statusBadge(status: string) {
  const colours: Record<string, string> = {
    completed: 'text-green-400',
    complete:  'text-green-400',
    running:   'text-blue-400',
    pending:   'text-gray-400',
    failed:    'text-red-400',
  }
  return <span className={`text-xs font-mono ${colours[status] ?? 'text-gray-400'}`}>{status}</span>
}

function stagesCell(run: RunSummary) {
  if (run.status === 'running') {
    const progress = Math.round(run.progress * 100)
    return <div className="text-xs text-blue-400">{progress}%</div>
  }
  if (run.stage_count != null && run.stage_count > 0) {
    return <div className="text-xs text-gray-400">{run.stage_count}</div>
  }
  return <div className="text-xs text-gray-600">—</div>
}

export default function RunList({ slug: _slug, runs, onRunClick, onCompare, onRefresh, onStartFrom }: Props) {
  const navigate = useNavigate()
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [statusFilter, setStatusFilter] = useState<Set<string>>(new Set())
  const [datasetFilter, setDatasetFilter] = useState('')
  const [pipelineFilter, setPipelineFilter] = useState('')
  const [protectedOnly, setProtectedOnly] = useState(false)
  const [groupByDataset, setGroupByDataset] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  function toggleStatus(s: string) {
    setStatusFilter(prev => {
      const next = new Set(prev)
      if (next.has(s)) next.delete(s)
      else next.add(s)
      return next
    })
  }

  function toggleSelect(id: string) {
    setSelectedIds(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  // Unique values for filter dropdowns (from loaded runs)
  const uniqueDatasets = [...new Set(runs.map(r => r.dataset_id).filter(Boolean))]
  const uniquePipelines = [...new Set(runs.map(r => r.pipeline_version).filter(Boolean))]

  const filtered = runs.filter(r => {
    if (statusFilter.size > 0 && !statusFilter.has(r.status)) return false
    if (datasetFilter && r.dataset_id !== datasetFilter) return false
    if (pipelineFilter && r.pipeline_version !== pipelineFilter) return false
    if (protectedOnly && !r.protected) return false
    return true
  })

  const hasActiveFilter = statusFilter.size > 0 || datasetFilter || pipelineFilter || protectedOnly

  async function handleDelete(run: RunSummary) {
    if (!confirm(`Delete run "${run.run_name || run.run_id.slice(0, 8)}"?`)) return
    try {
      await deleteRun(run.city_slug, run.run_id)
      onRefresh()
    } catch (e) {
      setActionError(String(e))
    }
  }

  async function handleBulkDelete() {
    const ids = [...selectedIds]
    if (!confirm(`Delete ${ids.length} run${ids.length === 1 ? '' : 's'}? This cannot be undone.`)) return
    const failures: string[] = []
    for (const id of ids) {
      const run = runs.find(r => r.run_id === id)
      try {
        await deleteRun(run?.city_slug ?? _slug, id)
      } catch (e) {
        failures.push(`${id.slice(0, 8)}: ${String(e)}`)
      }
    }
    setSelectedIds(new Set())
    onRefresh()
    if (failures.length > 0) setActionError(`Some runs could not be deleted:\n${failures.join('\n')}`)
  }

  async function handleProtectToggle(run: RunSummary) {
    try {
      if (run.protected) await unprotectRun(run.city_slug, run.run_id)
      else await protectRun(run.city_slug, run.run_id)
      onRefresh()
    } catch (e) {
      setActionError(String(e))
    }
  }

  const selectedArr = [...selectedIds]

  // Group runs by dataset when toggled
  type RunGroup = { key: string; label: string; runs: RunSummary[] }
  const runGroups: RunGroup[] = groupByDataset && uniqueDatasets.length > 1
    ? [
        ...uniqueDatasets.map(dsId => ({
          key: dsId,
          label: dsId,
          runs: filtered.filter(r => r.dataset_id === dsId),
        })).filter(g => g.runs.length > 0),
        ...(filtered.some(r => !r.dataset_id)
          ? [{ key: '__none__', label: 'No dataset', runs: filtered.filter(r => !r.dataset_id) }]
          : []),
      ]
    : [{ key: '__all__', label: '', runs: filtered }]

  function renderRows(rowRuns: RunSummary[]) {
    return rowRuns.map(run => (
      <tr
        key={run.run_id}
        className={`border-b border-gray-800/50 hover:bg-gray-800/30 cursor-pointer ${
          selectedIds.has(run.run_id) ? 'bg-blue-900/10' : ''
        }`}
      >
        <td className="px-3 py-3" onClick={e => e.stopPropagation()}>
          <input
            type="checkbox"
            checked={selectedIds.has(run.run_id)}
            onChange={() => toggleSelect(run.run_id)}
            className="accent-blue-500"
          />
        </td>
        <td className="px-4 py-3" onClick={() => onRunClick(run.run_id)}>
          <div className="font-medium text-white flex items-center gap-1">
            {run.run_name || <span className="font-mono text-gray-400">{run.run_id.slice(0, 8)}</span>}
            {run.protected && <span className="text-xs text-yellow-500" title="Protected">🔒</span>}
          </div>
          <div className="text-gray-600 text-xs font-mono">{run.run_id}</div>
        </td>
        <td className="px-4 py-3" onClick={() => onRunClick(run.run_id)}>
          {statusBadge(run.status)}
        </td>
        <td className="px-3 py-3" onClick={() => onRunClick(run.run_id)}>
          {run.dataset_id ? (
            <span className="text-xs font-mono text-gray-400 bg-gray-800 px-1.5 py-0.5 rounded">
              {run.dataset_id.slice(0, 8)}
            </span>
          ) : <span className="text-gray-600 text-xs">—</span>}
        </td>
        <td className="px-3 py-3" onClick={() => onRunClick(run.run_id)}>
          {run.pipeline_version ? (
            <span className="text-xs text-gray-500 bg-gray-800 px-1.5 py-0.5 rounded">
              v{run.pipeline_version}
            </span>
          ) : <span className="text-gray-600 text-xs">—</span>}
        </td>
        <td className="px-4 py-3" onClick={() => onRunClick(run.run_id)}>
          {stagesCell(run)}
        </td>
        <td className="px-4 py-3 text-gray-400 text-xs" onClick={() => onRunClick(run.run_id)}>
          {new Date(run.started_at).toLocaleString()}
        </td>
        <td className="px-3 py-3 sticky right-0 bg-gray-950 border-l border-gray-800/50" onClick={e => e.stopPropagation()}>
          <div className="flex items-center gap-0.5 justify-end">
            <button
              onClick={() => handleProtectToggle(run)}
              title={run.protected ? 'Protected — click to unprotect' : 'Unprotected — click to protect'}
              className={`p-1 rounded transition-colors ${run.protected ? 'text-amber-400 hover:text-amber-300 hover:bg-amber-900/30' : 'text-gray-600 hover:text-gray-400 hover:bg-gray-800'}`}
            >
              {run.protected ? (
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                  <path fillRule="evenodd" d="M12 1.5a5.25 5.25 0 00-5.25 5.25v3a3 3 0 00-3 3v6.75a3 3 0 003 3h10.5a3 3 0 003-3v-6.75a3 3 0 00-3-3v-3c0-2.9-2.35-5.25-5.25-5.25zm3.75 8.25v-3a3.75 3.75 0 10-7.5 0v3h7.5z" clipRule="evenodd" />
                </svg>
              ) : (
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-4 h-4">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 10.5V6.75a4.5 4.5 0 119 0v3.75M3.75 21.75h10.5a2.25 2.25 0 002.25-2.25v-6.75a2.25 2.25 0 00-2.25-2.25H3.75a2.25 2.25 0 00-2.25 2.25v6.75a2.25 2.25 0 002.25 2.25z" />
                </svg>
              )}
            </button>
            {onStartFrom && (
              <button
                onClick={() => onStartFrom(run.run_id)}
                title="New run seeded from this config"
                className="p-1 rounded text-gray-600 hover:text-gray-300 hover:bg-gray-800 transition-colors"
              >
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-4 h-4">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 17.25v3.375c0 .621-.504 1.125-1.125 1.125h-9.75a1.125 1.125 0 01-1.125-1.125V7.875c0-.621.504-1.125 1.125-1.125H6.75a9.06 9.06 0 011.5.124m7.5 10.376h3.375c.621 0 1.125-.504 1.125-1.125V11.25c0-4.46-3.243-8.161-7.5-8.878a9.06 9.06 0 00-1.5-.124H9.375c-.621 0-1.125.504-1.125 1.125v3.5m7.5 10.375H9.375a1.125 1.125 0 01-1.125-1.125v-9.25m12 6.625v-1.875a3.375 3.375 0 00-3.375-3.375h-1.5a1.125 1.125 0 01-1.125-1.125v-1.5a3.375 3.375 0 00-3.375-3.375H9.75" />
                </svg>
              </button>
            )}
            {(run.status === 'completed' || run.status === 'complete') && (
              <button
                onClick={() => navigate(`/${run.city_slug}/runs/${run.run_id}#export`)}
                title="Export results"
                className="p-1 rounded text-gray-600 hover:text-gray-300 hover:bg-gray-800 transition-colors"
              >
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-4 h-4">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 6H5.25A2.25 2.25 0 003 8.25v10.5A2.25 2.25 0 005.25 21h10.5A2.25 2.25 0 0018 18.75V10.5m-10.5 6L21 3m0 0h-5.25M21 3v5.25" />
                </svg>
              </button>
            )}
            <button
              onClick={() => onRunClick(run.run_id)}
              title="View run details"
              className="p-1 rounded text-gray-600 hover:text-gray-300 hover:bg-gray-800 transition-colors"
            >
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-4 h-4">
                <path strokeLinecap="round" strokeLinejoin="round" d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.964-7.178z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </button>
            <button
              onClick={() => !run.protected && handleDelete(run)}
              disabled={run.protected}
              title={run.protected ? 'Unprotect before deleting' : 'Delete run'}
              className={`p-1 rounded transition-colors ${run.protected ? 'text-gray-700 cursor-not-allowed' : 'text-gray-600 hover:text-red-400 hover:bg-gray-800'}`}
            >
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-4 h-4">
                <path strokeLinecap="round" strokeLinejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
              </svg>
            </button>
          </div>
        </td>
      </tr>
    ))
  }

  return (
    <div className="flex gap-4">
      {/* Filter sidebar */}
      <div className="w-48 flex-shrink-0">
        <div className="bg-gray-900 border border-gray-800 rounded-lg p-3">
          <div className="font-semibold text-gray-400 text-xs uppercase mb-2">Filters</div>

          {/* Status filter */}
          <div className="mb-3">
            <div className="text-xs text-gray-500 mb-1">Status</div>
            {STATUS_OPTS.map(s => (
              <label key={s} className="flex items-center gap-2 text-xs text-gray-300 cursor-pointer mb-1">
                <input
                  type="checkbox"
                  checked={statusFilter.has(s)}
                  onChange={() => toggleStatus(s)}
                  className="accent-blue-500"
                />
                {s}
              </label>
            ))}
          </div>

          {/* Dataset filter */}
          {uniqueDatasets.length > 0 && (
            <div className="mb-3">
              <div className="text-xs text-gray-500 mb-1">Dataset</div>
              <select
                value={datasetFilter}
                onChange={e => setDatasetFilter(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-gray-200"
              >
                <option value="">All datasets</option>
                {uniqueDatasets.map(d => (
                  <option key={d} value={d}>{d.slice(0, 10)}</option>
                ))}
              </select>
            </div>
          )}

          {/* Group by dataset toggle */}
          {uniqueDatasets.length > 1 && (
            <div className="mb-3">
              <label className="flex items-center gap-2 text-xs text-gray-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={groupByDataset}
                  onChange={e => setGroupByDataset(e.target.checked)}
                  className="accent-blue-500"
                />
                Group by dataset
              </label>
            </div>
          )}

          {/* Pipeline version filter */}
          {uniquePipelines.length > 0 && (
            <div className="mb-3">
              <div className="text-xs text-gray-500 mb-1">Pipeline version</div>
              <select
                value={pipelineFilter}
                onChange={e => setPipelineFilter(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-gray-200"
              >
                <option value="">All versions</option>
                {uniquePipelines.map(v => (
                  <option key={v} value={v}>v{v}</option>
                ))}
              </select>
            </div>
          )}

          {/* Protected filter */}
          <div className="mb-3">
            <label className="flex items-center gap-2 text-xs text-gray-300 cursor-pointer">
              <input
                type="checkbox"
                checked={protectedOnly}
                onChange={e => setProtectedOnly(e.target.checked)}
                className="accent-blue-500"
              />
              Protected only
            </label>
          </div>

          {hasActiveFilter && (
            <button
              onClick={() => {
                setStatusFilter(new Set())
                setDatasetFilter('')
                setPipelineFilter('')
                setProtectedOnly(false)
              }}
              className="text-xs text-gray-500 hover:text-gray-300"
            >
              Clear filters
            </button>
          )}
        </div>

        {selectedArr.length === 2 && (
          <div className="mt-3">
            <button
              onClick={() => onCompare(selectedArr[0], selectedArr[1])}
              className="w-full px-3 py-2 text-sm bg-purple-700 hover:bg-purple-600 text-white rounded"
            >
              Compare Selected
            </button>
          </div>
        )}
        {selectedArr.length > 0 && selectedArr.length !== 2 && (
          <div className="mt-2 text-xs text-gray-500">Select exactly 2 to compare</div>
        )}
      </div>

      {/* Table */}
      <div className="flex-1 min-w-0">
        {actionError && (
          <div className="mb-3 bg-red-900/30 border border-red-700/50 rounded p-2 text-red-300 text-xs">
            {actionError}
            <button onClick={() => setActionError(null)} className="ml-2 text-red-500">×</button>
          </div>
        )}

        {/* Bulk action bar */}
        {selectedIds.size > 0 && (
          <div className="flex items-center gap-3 mb-2 px-2">
            <span className="text-sm text-gray-400">{selectedIds.size} selected</span>
            <button
              className="text-sm text-red-400 hover:text-red-300"
              onClick={handleBulkDelete}
            >
              Delete selected
            </button>
            <button
              className="text-sm text-gray-400 hover:text-gray-300"
              onClick={() => setSelectedIds(new Set())}
            >
              Clear
            </button>
          </div>
        )}

        {filtered.length === 0 ? (
          <div className="text-center py-16 text-gray-600">
            {runs.length === 0 ? 'No runs yet.' : 'No runs match the current filters.'}
          </div>
        ) : (
          <div className="border border-gray-800 rounded-lg overflow-hidden">
            <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[720px]">
              <thead>
                <tr className="bg-gray-900/50 border-b border-gray-800">
                  <th className="w-8 px-3 py-2">
                    <input
                      type="checkbox"
                      checked={filtered.length > 0 && filtered.every(r => selectedIds.has(r.run_id))}
                      onChange={e => {
                        const next = new Set(e.target.checked ? filtered.map(r => r.run_id) : [])
                        setSelectedIds(next)
                      }}
                      className="accent-blue-500"
                    />
                  </th>
                  <th className="text-left px-4 py-2 text-gray-400 font-medium">Name / ID</th>
                  <th className="text-left px-4 py-2 text-gray-400 font-medium">Status</th>
                  <th className="text-left px-3 py-2 text-gray-400 font-medium">Dataset</th>
                  <th className="text-left px-3 py-2 text-gray-400 font-medium">Pipeline</th>
                  <th className="text-left px-4 py-2 text-gray-400 font-medium">Stages</th>
                  <th className="text-left px-4 py-2 text-gray-400 font-medium">Created</th>
                  <th className="text-right px-4 py-2 sticky right-0 bg-gray-900" />
                </tr>
              </thead>
              <tbody>
                {runGroups.map(group => (
                  <>
                    {groupByDataset && group.key !== '__all__' && (
                      <tr key={`group-${group.key}`} className="bg-gray-900/70 sticky top-0">
                        <td colSpan={8} className="px-4 py-1.5 text-xs text-gray-400 font-mono border-b border-gray-700 bg-gray-900/70">
                          {group.key === '__none__' ? 'No dataset' : group.label}
                        </td>
                      </tr>
                    )}
                    {renderRows(group.runs)}
                  </>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
