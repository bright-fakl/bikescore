import { useEffect, useState } from 'react'
import { useParams, useSearchParams, Link } from 'react-router-dom'
import { compareRuns, fetchRunManifest } from '../api/client'
import SpatialDeltaMap from '../components/SpatialDeltaMap'
import type { RunComparison as RunComparisonType, RunManifest } from '../api/types'

type Tab = 'config' | 'output' | 'map'

function diffValue(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

export default function RunComparison() {
  const { slug } = useParams<{ slug: string }>()
  const [searchParams] = useSearchParams()
  const runA = searchParams.get('run_a') ?? ''
  const runB = searchParams.get('run_b') ?? ''

  const [comparison, setComparison] = useState<RunComparisonType | null>(null)
  const [manifestA, setManifestA] = useState<RunManifest | null>(null)
  const [manifestB, setManifestB] = useState<RunManifest | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('config')

  useEffect(() => {
    if (!runA || !runB || !slug) return
    setLoading(true)
    setError(null)
    Promise.all([
      compareRuns(slug, runA, runB),
      fetchRunManifest(slug, runA),
      fetchRunManifest(slug, runB),
    ]).then(([comp, ma, mb]) => {
      setComparison(comp)
      setManifestA(ma)
      setManifestB(mb)
    }).catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }, [runA, runB, slug])

  if (!runA || !runB) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center text-gray-500">
        Select two runs to compare from the run list.
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 flex flex-col">
      <div className="border-b border-gray-800 bg-gray-900/50 flex-shrink-0">
        <div className="max-w-7xl mx-auto px-6 py-3">
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            <Link to={`/${slug}`} className="hover:text-gray-300">{slug}</Link>
            <span className="mx-1.5">›</span>
            <span className="text-gray-300">Compare</span>
          </div>

          {/* Two-column header */}
          <div className="grid grid-cols-2 gap-6 mt-2">
            <div>
              <div className="text-xs text-gray-500 mb-0.5">Run A</div>
              <div className="font-semibold text-white">
                {manifestA?.name || runA.slice(0, 8)}
              </div>
              {manifestA?.created_at && (
                <div className="text-xs text-gray-500">
                  {new Date(manifestA.created_at).toLocaleString()}
                </div>
              )}
            </div>
            <div>
              <div className="text-xs text-gray-500 mb-0.5">Run B</div>
              <div className="font-semibold text-white">
                {manifestB?.name || runB.slice(0, 8)}
              </div>
              {manifestB?.created_at && (
                <div className="text-xs text-gray-500">
                  {new Date(manifestB.created_at).toLocaleString()}
                </div>
              )}
            </div>
          </div>

          <div className="flex gap-0 mt-3 -mb-px">
            {(['config', 'output', 'map'] as Tab[]).map(t => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-4 py-2 text-sm border-b-2 capitalize ${
                  tab === t ? 'border-blue-500 text-white' : 'border-transparent text-gray-500 hover:text-gray-300'
                }`}
              >
                {t === 'config' ? 'Config Diff' : t === 'output' ? 'Output Diff' : 'Map'}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-auto">
        {loading && (
          <div className="flex items-center justify-center h-40 text-gray-500">Loading…</div>
        )}
        {error && (
          <div className="flex items-center justify-center h-40 text-red-400">{error}</div>
        )}
        {!loading && !error && comparison && (
          <div className="max-w-7xl mx-auto px-6 py-6">
            {tab === 'config' && (
              <div>
                {comparison.config_diff.length === 0 ? (
                  <div className="text-gray-500 text-sm">No config differences.</div>
                ) : (
                  <table className="w-full text-sm border border-gray-800 rounded-lg overflow-hidden">
                    <thead>
                      <tr className="bg-gray-900/50 border-b border-gray-800">
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Stage</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Param</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Run A</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Run B</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.config_diff.map((d, i) => (
                        <tr key={i} className="border-b border-gray-800/50 bg-yellow-900/10">
                          <td className="px-4 py-2 font-mono text-xs text-gray-300">{d.stage}</td>
                          <td className="px-4 py-2 font-mono text-xs text-gray-300">{d.param_key}</td>
                          <td className="px-4 py-2 font-mono text-xs text-red-300">{diffValue(d.old_value)}</td>
                          <td className="px-4 py-2 font-mono text-xs text-green-300">{diffValue(d.new_value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {tab === 'output' && (
              <div>
                {comparison.output_diff.length === 0 ? (
                  <div className="text-gray-500 text-sm">No output differences detected.</div>
                ) : (
                  <table className="w-full text-sm border border-gray-800 rounded-lg overflow-hidden">
                    <thead>
                      <tr className="bg-gray-900/50 border-b border-gray-800">
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Stage</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Run A Hash</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Run B Hash</th>
                        <th className="text-left px-4 py-2 text-gray-400 font-medium">Match</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.output_diff.map((d, i) => (
                        <tr key={i} className={`border-b border-gray-800/50 ${d.differs ? 'bg-red-900/10' : ''}`}>
                          <td className="px-4 py-2 font-mono text-xs text-gray-300">{d.stage}</td>
                          <td className="px-4 py-2 font-mono text-xs text-gray-500">{d.run_a_hash?.slice(0, 12) ?? '—'}</td>
                          <td className="px-4 py-2 font-mono text-xs text-gray-500">{d.run_b_hash?.slice(0, 12) ?? '—'}</td>
                          <td className="px-4 py-2 text-xs">
                            {d.differs
                              ? <span className="text-red-400">✗ differ</span>
                              : <span className="text-green-400">✓ match</span>
                            }
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {tab === 'map' && (
              <SpatialDeltaMap citySlug={slug!} runIdA={runA} runIdB={runB} />
            )}
          </div>
        )}
      </div>
    </div>
  )
}
