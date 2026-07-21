import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { runValidation } from '../api/client'
import type { ValidationReport, ValidationColumnDiff } from '../api/types'

const STAGES = ['parse', 'attributes', 'segment', 'stress',
  'graph', 'connectivity', 'scores', 'neighborhood', 'export',
  'destinations', 'jobs', 'census']

function diffCell(diff: ValidationColumnDiff) {
  return (
    <div className={`text-xs ${diff.passed ? 'text-green-400' : 'text-red-400'}`}>
      {diff.passed ? '✓' : `✗ ${diff.n_differ} differ`}
      {diff.max_diff !== null && `, max Δ=${diff.max_diff.toExponential(2)}`}
    </div>
  )
}

export default function ValidationView() {
  const { slug, stage: stageParam } = useParams<{ slug: string; stage: string }>()
  const [selectedStage, setSelectedStage] = useState(stageParam ?? '')
  const [running, setRunning] = useState(false)
  const [report, setReport] = useState<ValidationReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (stageParam) setSelectedStage(stageParam)
  }, [stageParam])

  async function handleRun() {
    if (!slug || !selectedStage) return
    setRunning(true)
    setError(null)
    setReport(null)
    try {
      const r = await runValidation(slug, selectedStage)
      setReport(r)
    } catch (e) {
      setError(String(e))
    } finally {
      setRunning(false)
    }
  }

  const columns = report ? Object.entries(report.columns) : []
  const passing = columns.filter(([, d]) => d.passed).length

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200">
      <div className="border-b border-gray-800 bg-gray-900/50">
        <div className="max-w-5xl mx-auto px-6 py-3">
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            <Link to={`/${slug}`} className="hover:text-gray-300">{slug}</Link>
            <span className="mx-1.5">›</span>
            <span className="text-gray-300">Validate</span>
          </div>
          <h1 className="text-xl font-bold text-white">Validation</h1>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-6 space-y-6">
        {/* Controls */}
        <div className="flex gap-3 items-center">
          <select
            className="bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white"
            value={selectedStage}
            onChange={e => setSelectedStage(e.target.value)}
          >
            <option value="">— select stage —</option>
            {STAGES.map(s => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <button
            onClick={handleRun}
            disabled={running || !selectedStage}
            className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
          >
            {running ? 'Running…' : 'Run Validation'}
          </button>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-900/30 border border-red-700/50 rounded p-4 text-red-300 text-sm">
            {error.includes('no reference') || error.includes('404')
              ? 'No reference data available for this stage. Run /export-reference first.'
              : error
            }
          </div>
        )}

        {/* Results */}
        {report && (
          <div className="space-y-4">
            {/* Summary */}
            <div className={`rounded-lg p-4 border ${report.passed ? 'bg-green-900/20 border-green-700/50' : 'bg-red-900/20 border-red-700/50'}`}>
              <div className="flex items-center gap-3">
                <span className={`text-2xl ${report.passed ? 'text-green-400' : 'text-red-400'}`}>
                  {report.passed ? '✓' : '✗'}
                </span>
                <div>
                  <div className={`font-bold ${report.passed ? 'text-green-300' : 'text-red-300'}`}>
                    {report.passed ? 'Passed' : 'Failed'}
                  </div>
                  <div className="text-sm text-gray-400">
                    {report.rows_total} rows ·{' '}
                    {report.rows_differing > 0 ? `${report.rows_differing} differ ·` : ''}{' '}
                    {passing}/{columns.length} columns pass
                    {report.wall_time_seconds && ` · ${report.wall_time_seconds.toFixed(1)}s`}
                  </div>
                </div>
              </div>
            </div>

            {/* Column table */}
            {columns.length > 0 && (
              <div className="border border-gray-800 rounded-lg overflow-hidden">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="bg-gray-900/50 border-b border-gray-800">
                      <th className="text-left px-4 py-2 text-gray-400 font-medium">Column</th>
                      <th className="text-left px-4 py-2 text-gray-400 font-medium">Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {columns.map(([col, diff]) => (
                      <tr key={col} className={`border-b border-gray-800/50 ${diff.passed ? '' : 'bg-red-900/10'}`}>
                        <td className="px-4 py-2 font-mono text-xs text-gray-300">{col}</td>
                        <td className="px-4 py-2">{diffCell(diff)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
