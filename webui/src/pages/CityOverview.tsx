import { useEffect, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { fetchCity, fetchCityRuns, fetchWorkspace, fetchDataset } from '../api/client'
import type { CityInfo, RunSummary, WorkspaceResponse, DatasetResponse } from '../api/types'
import RunList from '../components/RunList'
import NewRunModal from '../components/NewRunModal'

export default function CityOverview() {
  const { slug } = useParams<{ slug: string }>()
  const navigate = useNavigate()
  const [city, setCity] = useState<CityInfo | null>(null)
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [workspace, setWorkspace] = useState<WorkspaceResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showNewRun, setShowNewRun] = useState(false)
  const [likeSeed, setLikeSeed] = useState<string | undefined>(undefined)
  const [activeDataset, setActiveDataset] = useState<DatasetResponse | null>(null)

  async function load() {
    if (!slug) return
    setLoading(true)
    setError(null)
    try {
      const [cityData, runsData, wsData] = await Promise.all([
        fetchCity(slug),
        fetchCityRuns(slug),
        fetchWorkspace(slug).catch(() => null),
      ])
      setCity(cityData)
      setRuns(runsData)
      setWorkspace(wsData)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [slug])

  const activeDatasetId = workspace?.dataset_id || city?.active_dataset_id || ''
  const latestPipelineVersion = runs.find(r => r.status === 'completed')?.pipeline_version ?? ''

  useEffect(() => {
    if (!activeDatasetId) { setActiveDataset(null); return }
    fetchDataset(activeDatasetId, slug!).then(setActiveDataset).catch(() => setActiveDataset(null))
  }, [activeDatasetId])

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-gray-500">Loading…</div>
      </div>
    )
  }

  if (error || !city) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-red-400">{error ?? 'City not found'}</div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200">
      {/* Top bar */}
      <div className="border-b border-gray-800 bg-gray-900/50">
        <div className="max-w-6xl mx-auto px-6 py-3">
          {/* Breadcrumb */}
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            <span className="text-gray-300">{city.name}{city.region ? `, ${city.region}` : ''}</span>
          </div>

          {/* Header row */}
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl font-bold text-white">
              {city.name}{city.region ? `, ${city.region}` : ''}
            </h1>
            <span className="text-xs bg-gray-800 text-gray-400 px-2 py-0.5 rounded font-mono">
              {city.slug}
            </span>

            {/* Active dataset chip */}
            {activeDatasetId ? (
              <button
                onClick={() => navigate(`/${slug}/datasets`)}
                className={`text-xs px-2 py-0.5 rounded font-mono ${
                  activeDataset?.source_available === false
                    ? 'bg-orange-900/40 text-orange-400 border border-orange-800 hover:bg-orange-900/60'
                    : 'bg-gray-800 text-gray-300 hover:bg-gray-700'
                }`}
                title={activeDataset?.source_available === false
                  ? `Dataset unavailable (files deleted): ${activeDatasetId}`
                  : `Active dataset: ${activeDatasetId}`}
              >
                {activeDataset?.source_available === false ? '⚠ ' : ''}
                {activeDataset?.name || activeDatasetId.slice(0, 14)}
              </button>
            ) : (
              <span className="text-xs bg-red-900/40 text-red-400 border border-red-800 px-2 py-0.5 rounded">
                No dataset
              </span>
            )}

            {/* Pipeline version badge */}
            {latestPipelineVersion && (
              <span className="text-xs bg-gray-800 text-gray-500 px-2 py-0.5 rounded">
                v{latestPipelineVersion}
              </span>
            )}

            <div className="ml-auto flex items-center gap-2">
              <button
                onClick={() => navigate(`/${slug}/config`)}
                className="px-3 py-1.5 text-sm text-gray-300 hover:text-white border border-gray-700 hover:border-gray-500 rounded"
              >
                Edit Config
              </button>
              <button
                onClick={() => navigate(`/${slug}/datasets`)}
                className="px-3 py-1.5 text-sm text-gray-300 hover:text-white border border-gray-700 hover:border-gray-500 rounded"
              >
                Datasets
              </button>
<button
                onClick={() => { setLikeSeed(undefined); setShowNewRun(true) }}
                className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded"
              >
                New Run
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Main content */}
      <div className="max-w-6xl mx-auto px-6 py-6">
        <RunList
          slug={slug!}
          runs={runs}
          onRunClick={runId => navigate(`/${slug}/runs/${runId}`)}
          onCompare={(a, b) => navigate(`/${slug}/compare?run_a=${a}&run_b=${b}`)}
          onRefresh={load}
          onStartFrom={runId => { setLikeSeed(runId); setShowNewRun(true) }}
        />
      </div>

      {showNewRun && (
        <NewRunModal
          slug={slug!}
          hasDataset={!!activeDatasetId}
          initialLikeRunId={likeSeed}
          onClose={() => { setShowNewRun(false); setLikeSeed(undefined) }}
          onStarted={runId => {
            setShowNewRun(false)
            setLikeSeed(undefined)
            navigate(`/${slug}/runs/${runId}`)
          }}
        />
      )}
    </div>
  )
}
