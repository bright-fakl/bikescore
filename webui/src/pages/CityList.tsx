import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchCities, createCity, fetchTemplates, deleteCity } from '../api/client'
import type { CityInfo } from '../api/types'
import { useCityStore } from '../stores/cityStore'

function statusDot(status: string): string {
  switch (status) {
    case 'complete': return '🟢'
    case 'running': return '🔵'
    case 'failed': return '🔴'
    case 'resumed': return '🟡'
    case 'pending': return '⚪'
    default: return '⚫'
  }
}

function overallScore(city: CityInfo): number | null {
  const latest = city.runs[0]
  if (!latest) return null
  const sc = latest.stages?.['neighborhood']
  if (!sc?.metrics) return null
  return (sc.metrics as Record<string, unknown>).overall_score as number ?? null
}

function scoreChip(score: number | null) {
  if (score === null) return <span className="text-gray-600">—</span>
  const bg = score >= 70 ? 'bg-green-700' : score >= 40 ? 'bg-yellow-700' : 'bg-red-700'
  return <span className={`${bg} text-white text-xs px-2 py-0.5 rounded`}>{score.toFixed(1)}</span>
}

type Template = { slug: string; name: string; country: string; region: string | null }

interface NewCityModalProps {
  onClose: () => void
  onCreated: () => void
}

function NewCityModal({ onClose, onCreated }: NewCityModalProps) {
  const [name, setName] = useState('')
  const [country, setCountry] = useState('united states')
  const [region, setRegion] = useState('')
  const [fips, setFips] = useState('')
  const [templateSlug, setTemplateSlug] = useState('')
  const [templates, setTemplates] = useState<Template[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchTemplates().then(setTemplates).catch(() => {})
  }, [])

  async function submit() {
    if (!name.trim()) return
    setLoading(true)
    setError(null)
    try {
      await createCity({
        name: name.trim(),
        country: country.trim() || 'united states',
        region: region.trim() || undefined,
        fips: fips.trim() || undefined,
        template_slug: templateSlug || undefined,
      })
      onCreated()
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-gray-900 border border-gray-700 rounded-lg p-6 w-96 space-y-4" onClick={e => e.stopPropagation()}>
        <div className="font-bold text-white text-lg">Add City</div>
        {error && <div className="text-red-400 text-sm">{error}</div>}
        <div className="space-y-3">
          <label className="block">
            <span className="text-gray-400 text-xs">City name *</span>
            <input
              className="mt-1 w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-white placeholder:text-gray-600 text-sm"
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="Washington"
            />
          </label>
          <label className="block">
            <span className="text-gray-400 text-xs">Country</span>
            <input
              className="mt-1 w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-white placeholder:text-gray-600 text-sm"
              value={country}
              onChange={e => setCountry(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-gray-400 text-xs">State/Region</span>
            <input
              className="mt-1 w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-white placeholder:text-gray-600 text-sm"
              value={region}
              onChange={e => setRegion(e.target.value)}
              placeholder="District of Columbia"
            />
          </label>
          <label className="block">
            <span className="text-gray-400 text-xs">FIPS code (US)</span>
            <input
              className="mt-1 w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-white placeholder:text-gray-600 text-sm font-mono"
              value={fips}
              onChange={e => setFips(e.target.value)}
              placeholder="1150000"
            />
          </label>
          {templates.length > 0 && (
            <label className="block">
              <span className="text-gray-400 text-xs">Template</span>
              <select
                className="mt-1 w-full bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-white placeholder:text-gray-600 text-sm"
                value={templateSlug}
                onChange={e => {
                  const slug = e.target.value
                  setTemplateSlug(slug)
                  const t = templates.find(t => t.slug === slug)
                  if (t) {
                    setName(t.name)
                    setCountry(t.country)
                    setRegion(t.region ?? '')
                  }
                }}
              >
                <option value="">— none —</option>
                {templates.map(t => (
                  <option key={t.slug} value={t.slug}>
                    {t.name}{t.region ? `, ${t.region}` : ''} ({t.country})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div className="flex gap-2 justify-end pt-2">
          <button
            onClick={onClose}
            className="px-3 py-1.5 text-sm text-gray-400 hover:text-white"
          >Cancel</button>
          <button
            onClick={submit}
            disabled={!name.trim() || loading}
            className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
          >
            {loading ? 'Creating…' : 'Create'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function CityList() {
  const navigate = useNavigate()
  const { setCities } = useCityStore()
  const [cities, setCitiesLocal] = useState<CityInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchCities()
      setCitiesLocal(data)
      setCities(data)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const lastRun = (city: CityInfo) => city.runs[0] ?? null

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200">
      <div className="max-w-5xl mx-auto px-6 py-8">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold text-white">Cities</h1>
            <p className="text-gray-500 text-sm mt-0.5">BNA pipeline projects</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => navigate('/_/destinations')}
              className="px-4 py-2 border border-gray-700 hover:border-gray-500 text-gray-300 hover:text-white text-sm rounded"
            >
              Catalogs
            </button>
            <button
              onClick={() => navigate('/_/scenarios')}
              className="px-4 py-2 border border-gray-700 hover:border-gray-500 text-gray-300 hover:text-white text-sm rounded"
            >
              Scenarios
            </button>
            <button
              onClick={() => navigate('/_/osm-cache')}
              className="px-4 py-2 border border-gray-700 hover:border-gray-500 text-gray-300 hover:text-white text-sm rounded"
            >
              PBF Cache
            </button>
            <button
              onClick={() => setShowAdd(true)}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-sm rounded"
            >
              + Add City
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-900/30 border border-red-700/50 rounded p-4 mb-4 text-red-300 text-sm">
            {error}
          </div>
        )}

        {/* Loading */}
        {loading && (
          <div className="text-gray-500 text-sm">Loading cities…</div>
        )}

        {/* Empty state */}
        {!loading && !error && cities.length === 0 && (
          <div className="text-center py-20 text-gray-600">
            <div className="text-4xl mb-4">🏙️</div>
            <div className="text-lg font-semibold text-gray-500">No cities yet</div>
            <div className="text-sm mt-2">Click "Add City" to create your first project.</div>
          </div>
        )}

        {/* Table */}
        {!loading && cities.length > 0 && (
          <div className="border border-gray-800 rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800 bg-gray-900/50">
                  <th className="text-left px-4 py-2.5 text-gray-400 font-medium">City</th>
                  <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Dataset</th>
                  <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Last Run</th>
                  <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Status</th>
                  <th className="text-left px-4 py-2.5 text-gray-400 font-medium">Score</th>
                  <th className="px-4 py-2.5"></th>
                </tr>
              </thead>
              <tbody>
                {cities.map(city => {
                  const run = lastRun(city)
                  return (
                    <tr
                      key={city.slug}
                      onClick={() => navigate(`/${city.slug}`)}
                      className="border-b border-gray-800/50 hover:bg-gray-800/40 cursor-pointer"
                    >
                      <td className="px-4 py-3">
                        <div className="font-medium text-white">
                          {city.name}{city.region ? `, ${city.region}` : ''}
                        </div>
                        <div className="text-gray-500 text-xs font-mono">{city.slug}</div>
                      </td>
                      <td className="px-4 py-3">
                        {city.active_dataset_id ? (
                          <span className="text-xs font-mono text-gray-400 bg-gray-800 px-1.5 py-0.5 rounded" title={city.active_dataset_id}>
                            {city.active_dataset_label || city.active_dataset_id.slice(0, 8)}
                          </span>
                        ) : <span className="text-gray-600 text-xs">—</span>}
                      </td>
                      <td className="px-4 py-3 text-gray-400">
                        {run
                          ? new Date(run.started_at).toLocaleDateString()
                          : <span className="text-gray-600">—</span>
                        }
                      </td>
                      <td className="px-4 py-3">
                        {run
                          ? <span className="font-mono">{statusDot(run.status)} {run.status}</span>
                          : <span className="text-gray-600">—</span>
                        }
                      </td>
                      <td className="px-4 py-3">
                        {scoreChip(overallScore(city))}
                      </td>
                      <td className="px-4 py-3 text-right" onClick={e => e.stopPropagation()}>
                        <button
                          onClick={async () => {
                            if (!confirm(`Delete ${city.name}? This will permanently remove the city directory and all run data.`)) return
                            try {
                              await deleteCity(city.slug)
                              load()
                            } catch (e) {
                              setError(String(e))
                            }
                          }}
                          className="text-xs text-red-500 hover:text-red-300 opacity-40 hover:opacity-100 transition-opacity"
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showAdd && (
        <NewCityModal
          onClose={() => setShowAdd(false)}
          onCreated={() => { setShowAdd(false); load() }}
        />
      )}
    </div>
  )
}
