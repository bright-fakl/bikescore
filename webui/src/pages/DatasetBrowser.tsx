import { useEffect, useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { fetchDatasets, protectDataset, unprotectDataset, deleteDataset, renameDataset, fetchAcquireStatus } from '../api/client'
import type { DatasetResponse, DeletionSummary } from '../api/types'
import AcquireModal from '../components/AcquireModal'

function sizeFmt(mb: number): string {
  if (mb >= 1000) return `${(mb / 1000).toFixed(1)} GB`
  return `${mb.toFixed(1)} MB`
}

interface DatasetDetailProps {
  dataset: DatasetResponse
  citySlug: string
  onClose: () => void
  onProtectToggle: () => void
  onDelete: () => void
  onRename: (name: string) => void
}

function DatasetDetail({ dataset, citySlug, onClose, onProtectToggle, onDelete, onRename }: DatasetDetailProps) {
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [editName, setEditName] = useState<string | null>(null)

  function handleNameBlur() {
    if (editName !== null && editName !== dataset.name) {
      renameDataset(dataset.dataset_id, editName, citySlug)
        .then(() => onRename(editName))
        .catch(() => {})
    }
    setEditName(null)
  }

  return (
    <div className="w-80 border-l border-gray-800 bg-gray-900/80 flex flex-col flex-shrink-0">
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-800">
        {editName !== null ? (
          <input
            className="flex-1 bg-gray-800 border border-blue-600 rounded px-2 py-0.5 text-sm text-white focus:outline-none"
            value={editName}
            autoFocus
            onChange={e => setEditName(e.target.value)}
            onBlur={handleNameBlur}
            onKeyDown={e => {
              if (e.key === 'Enter') e.currentTarget.blur()
              if (e.key === 'Escape') { setEditName(null) }
            }}
          />
        ) : (
          <button
            className="font-semibold text-white text-sm truncate hover:text-blue-300 text-left"
            title="Click to rename"
            onClick={() => setEditName(dataset.name || '')}
          >
            {dataset.name || dataset.dataset_id.slice(0, 12)}
          </button>
        )}
        <button onClick={onClose} className="text-gray-500 hover:text-white ml-2 flex-shrink-0">✕</button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3 text-sm">
        <div>
          <div className="text-gray-500 text-xs mb-1">Dataset ID</div>
          <div className="font-mono text-gray-300 text-xs break-all">{dataset.dataset_id}</div>
        </div>

        <div>
          <div className="text-gray-500 text-xs mb-1">Acquired</div>
          <div className="text-gray-300">{new Date(dataset.acquired_at).toLocaleString()}</div>
        </div>

        <div>
          <div className="text-gray-500 text-xs mb-1">Size</div>
          <div className="text-gray-300">{sizeFmt(dataset.size_mb)}</div>
        </div>

        {dataset.source_url && (
          <div>
            <div className="text-gray-500 text-xs mb-1">Source</div>
            <div className="text-gray-300 text-xs break-all">{dataset.source_url}</div>
          </div>
        )}

        <div className="flex items-center gap-2">
          <div className="text-gray-500 text-xs">Source availability</div>
          {dataset.source_available
            ? <span className="text-xs text-green-400">available</span>
            : <span className="text-xs text-red-400">unavailable</span>
          }
        </div>

        {dataset.description && (
          <div>
            <div className="text-gray-500 text-xs mb-1">Description</div>
            <div className="text-gray-400 text-xs">{dataset.description}</div>
          </div>
        )}

        {dataset.tags.length > 0 && (
          <div>
            <div className="text-gray-500 text-xs mb-1">Tags</div>
            <div className="flex gap-1 flex-wrap">
              {dataset.tags.map(t => (
                <span key={t} className="text-xs bg-gray-700 text-gray-300 px-1.5 py-0.5 rounded">{t}</span>
              ))}
            </div>
          </div>
        )}

        {dataset.file_refs.length > 0 && (
          <div>
            <div className="text-gray-500 text-xs mb-1">Files</div>
            <div className="space-y-0.5">
              {dataset.file_refs.map(f => (
                <div key={f} className="font-mono text-xs text-gray-500">{f}</div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="border-t border-gray-800 p-4 space-y-2">
        <button
          onClick={onProtectToggle}
          className="w-full px-3 py-2 text-sm text-gray-300 border border-gray-700 hover:border-gray-500 rounded"
        >
          {dataset.protected ? 'Unprotect' : 'Protect'}
        </button>

        {!confirmDelete ? (
          <button
            onClick={() => setConfirmDelete(true)}
            className="w-full px-3 py-2 text-sm text-red-400 border border-red-800 hover:bg-red-900/30 rounded"
          >
            Delete
          </button>
        ) : (
          <div className="space-y-2">
            <div className="text-xs text-red-300">Data files will be deleted. The dataset record is retained as unavailable for provenance. Runs are not affected.</div>
            <div className="flex gap-2">
              <button
                onClick={() => setConfirmDelete(false)}
                className="flex-1 px-3 py-1.5 text-xs text-gray-400 border border-gray-700 rounded"
              >Cancel</button>
              <button
                onClick={onDelete}
                className="flex-1 px-3 py-1.5 text-xs bg-red-700 hover:bg-red-600 text-white rounded"
              >Confirm</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export default function DatasetBrowser() {
  const { slug } = useParams<{ slug: string }>()
  const [datasets, setDatasets] = useState<DatasetResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<DatasetResponse | null>(null)
  const [deletionResult, setDeletionResult] = useState<DeletionSummary | null>(null)
  const [showAcquire, setShowAcquire] = useState(false)
  const [acquireRunning, setAcquireRunning] = useState(false)
  const [acquireJobId, setAcquireJobId] = useState<string | null>(null)
  const [acquireCompleted, setAcquireCompleted] = useState(false)
  const acquirePollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const prevAcquireRunning = useRef(false)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchDatasets(slug!)
      setDatasets(data)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  // Poll for ongoing acquire job
  useEffect(() => {
    if (!slug) return
    function checkStatus() {
      fetchAcquireStatus(slug!).then(({ running, job_id }) => {
        setAcquireRunning(running)
        if (running && job_id) setAcquireJobId(job_id)
        if (!running && prevAcquireRunning.current) {
          setAcquireCompleted(true)
          load()
        }
        prevAcquireRunning.current = running
      }).catch(() => {})
    }
    checkStatus()
    acquirePollRef.current = setInterval(checkStatus, 3000)
    return () => {
      if (acquirePollRef.current) clearInterval(acquirePollRef.current)
    }
  }, [slug])

  async function handleProtectToggle(dataset: DatasetResponse) {
    try {
      if (dataset.protected) await unprotectDataset(dataset.dataset_id, slug!)
      else await protectDataset(dataset.dataset_id, slug!)
      setDatasets(prev => prev.map(d =>
        d.dataset_id === dataset.dataset_id ? { ...d, protected: !d.protected } : d
      ))
      if (selected?.dataset_id === dataset.dataset_id) {
        setSelected({ ...dataset, protected: !dataset.protected })
      }
    } catch (e) {
      alert(String(e))
    }
  }

  async function handleDelete(dataset: DatasetResponse) {
    try {
      const summary = await deleteDataset(dataset.dataset_id, slug!)
      setDeletionResult(summary)
      // Retain the record in the list; mark source unavailable (spec §2.3 soft-delete).
      const updated = { ...dataset, source_available: false }
      setDatasets(prev => prev.map(d => d.dataset_id === dataset.dataset_id ? updated : d))
      setSelected(updated)
    } catch (e) {
      alert(String(e))
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 flex flex-col">
      <div className="border-b border-gray-800 bg-gray-900/50">
        <div className="max-w-7xl mx-auto px-6 py-3">
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            {slug && <><Link to={`/${slug}`} className="hover:text-gray-300">{slug}</Link><span className="mx-1.5">›</span></>}
            <span className="text-gray-300">Datasets</span>
          </div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-white">Dataset Browser</h1>
            <div className="ml-auto flex items-center gap-2">
              <button
                onClick={() => setShowAcquire(true)}
                className="px-3 py-1.5 text-sm text-gray-300 hover:text-white border border-gray-700 hover:border-gray-500 rounded"
              >
                Acquire Data
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        {/* Table */}
        <div className="flex-1 overflow-auto">
          <div className="max-w-7xl mx-auto px-6 py-6">
            {/* Acquire completed banner */}
            {acquireCompleted && !acquireRunning && (
              <div className="mb-4 flex items-center gap-3 bg-green-900/30 border border-green-700 rounded-lg px-4 py-3 text-sm">
                <span className="text-green-400">✓</span>
                <span className="text-green-200">Data acquisition completed.</span>
                <button onClick={() => setAcquireCompleted(false)} className="ml-auto text-xs text-green-500 hover:text-green-300">×</button>
              </div>
            )}
            {/* Acquire-in-progress banner */}
            {acquireRunning && (
              <div className="mb-4 flex items-center gap-3 bg-blue-900/30 border border-blue-700 rounded-lg px-4 py-3 text-sm">
                <span className="animate-spin text-blue-400 text-base">↻</span>
                <span className="text-blue-200">Data acquisition is running in the background…</span>
                <button
                  onClick={() => setShowAcquire(true)}
                  className="ml-auto text-xs text-blue-300 hover:text-blue-100 underline"
                >
                  View progress
                </button>
              </div>
            )}

            {deletionResult && (
              <div className="mb-4 bg-green-900/30 border border-green-700/50 rounded p-3 text-green-300 text-sm">
                Deleted: {deletionResult.runs_deleted} runs, {deletionResult.stages_deleted} stages,{' '}
                {(deletionResult.bytes_reclaimed / 1e6).toFixed(1)} MB reclaimed.
                <button onClick={() => setDeletionResult(null)} className="ml-3 text-green-500 hover:text-green-300">×</button>
              </div>
            )}

            {error && (
              <div className="bg-red-900/30 border border-red-700/50 rounded p-3 text-red-300 text-sm mb-4">{error}</div>
            )}

            {loading ? (
              <div className="text-gray-500 text-sm">Loading datasets…</div>
            ) : datasets.length === 0 ? (
              <div className="text-center py-20 text-gray-600">
                <div className="text-3xl mb-3">📦</div>
                <div className="text-gray-500">No datasets available.</div>
                <div className="text-xs mt-2">Use "Acquire Data" to download city data.</div>
              </div>
            ) : (
              <div className="overflow-x-auto border border-gray-800 rounded-lg">
              <table className="w-full text-sm min-w-[700px]">
                <thead>
                  <tr className="bg-gray-900/50 border-b border-gray-800">
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Name / ID</th>
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Acquired</th>
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Size</th>
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Runs</th>
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Source</th>
                    <th className="text-left px-4 py-2.5 text-gray-400 font-medium sticky right-0 bg-gray-900">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {datasets.map(d => (
                    <tr
                      key={d.dataset_id}
                      onClick={() => setSelected(d)}
                      className={`border-b border-gray-800/50 cursor-pointer ${
                        selected?.dataset_id === d.dataset_id
                          ? 'bg-blue-900/20'
                          : 'hover:bg-gray-800/40'
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="text-white">{d.name || '—'}</div>
                        <div className="text-gray-500 text-xs font-mono">{d.dataset_id.slice(0, 16)}…</div>
                      </td>
                      <td className="px-4 py-3 text-gray-400">{new Date(d.acquired_at).toLocaleDateString()}</td>
                      <td className="px-4 py-3 text-gray-400">{sizeFmt(d.size_mb)}</td>
                      <td className="px-4 py-3 text-gray-400">
                        {d.run_count > 0 ? d.run_count : <span className="text-gray-600">—</span>}
                      </td>
                      <td className="px-4 py-3">
                        {d.source_available
                          ? <span className="text-xs text-green-400">● available</span>
                          : <span className="text-xs text-red-400">● unavailable</span>
                        }
                      </td>
                      <td className="px-4 py-3 sticky right-0 bg-gray-950 border-l border-gray-800/50" onClick={e => e.stopPropagation()}>
                        <button
                          onClick={() => handleProtectToggle(d)}
                          title={d.protected ? 'Click to unprotect' : 'Click to protect'}
                          className={`px-2 py-0.5 text-xs rounded border font-medium transition-colors ${
                            d.protected
                              ? 'bg-amber-900/40 text-amber-400 border-amber-700 hover:bg-amber-900/70'
                              : 'bg-transparent text-gray-600 border-gray-700 hover:text-gray-400'
                          }`}
                        >
                          {d.protected ? 'Protected' : 'Protect'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </div>

        {/* Detail panel */}
        {selected && (
          <DatasetDetail
            dataset={selected}
            citySlug={slug!}
            onClose={() => setSelected(null)}
            onProtectToggle={() => handleProtectToggle(selected)}
            onDelete={() => handleDelete(selected)}
            onRename={(name) => {
              const updated = { ...selected, name }
              setSelected(updated)
              setDatasets(prev => prev.map(d => d.dataset_id === selected.dataset_id ? updated : d))
            }}
          />
        )}
      </div>

      {showAcquire && (
        <AcquireModal
          slug={slug!}
          existingJobId={acquireJobId}
          onClose={() => setShowAcquire(false)}
          onJobStarted={(jobId) => { setAcquireRunning(true); setAcquireJobId(jobId) }}
          onComplete={() => {
            setShowAcquire(false)
            setAcquireRunning(false)
            setAcquireJobId(null)
            prevAcquireRunning.current = false
            load()
          }}
        />
      )}
    </div>
  )
}
