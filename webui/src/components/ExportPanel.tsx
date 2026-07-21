import { useEffect, useState } from 'react'
import {
  listExportTargets, listExportBundles, exportTarget, exportBundle, exportDownloadUrl,
} from '../api/client'
import type { ExportTargetInfo, ExportBundleInfo, ExportResult } from '../api/types'

interface Props {
  slug: string
  runId?: string
}

export default function ExportPanel({ slug, runId }: Props) {
  const [targets, setTargets] = useState<ExportTargetInfo[]>([])
  const [bundles, setBundles] = useState<ExportBundleInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [result, setResult] = useState<ExportResult | null>(null)
  const [fmt, setFmt] = useState<Record<string, string>>({})

  useEffect(() => {
    Promise.all([listExportTargets(slug), listExportBundles(slug)])
      .then(([t, b]) => { setTargets(t); setBundles(b) })
      .catch(e => setError(String((e as Error).message ?? e)))
      .finally(() => setLoading(false))
  }, [slug])

  async function run(label: string, fn: () => Promise<ExportResult>) {
    setBusy(label); setError(null); setResult(null)
    try { setResult(await fn()) }
    catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setBusy(null) }
  }

  if (loading) return <div className="p-6 text-gray-400">Loading…</div>

  return (
    <div className="p-6 text-gray-200">
      {error && <div className="mb-4 p-3 bg-red-900/40 border border-red-700 rounded text-red-200 text-sm">{error}</div>}

      {result && (
        <div className="mb-6 p-3 bg-gray-900 border border-gray-700 rounded text-sm">
          <div className="text-green-300 mb-2">Exported to <span className="font-mono">{result.output_dir}</span></div>
          <ul className="space-y-1">
            {result.written.map(p => (
              <li key={p}>
                <a className="text-blue-400 hover:underline font-mono" href={exportDownloadUrl(slug, p)}>{p}</a>
              </li>
            ))}
          </ul>
          {result.skipped.length > 0 && (
            <div className="mt-2 text-yellow-400">Skipped: {result.skipped.join('; ')}</div>
          )}
        </div>
      )}

      <section className="mb-8">
        <h2 className="text-lg mb-2">Bundles</h2>
        {bundles.length === 0 ? (
          <div className="text-gray-500 text-sm">No bundles defined.</div>
        ) : (
          <div className="space-y-2">
            {bundles.map(b => (
              <div key={b.name} className="flex items-center gap-3 p-3 bg-gray-900 border border-gray-800 rounded">
                <div className="flex-1">
                  <div className="font-mono">{b.name}</div>
                  <div className="text-xs text-gray-500">{b.targets.length} targets{b.versioned_dir ? ' · versioned dir' : ''}</div>
                </div>
                <button
                  disabled={busy !== null}
                  onClick={() => run(`bundle:${b.name}`, () => exportBundle(slug, { name: b.name, run_id: runId }))}
                  className="px-3 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded"
                >
                  {busy === `bundle:${b.name}` ? 'Exporting…' : 'Export bundle'}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="text-lg mb-2">Targets</h2>
        {targets.length === 0 ? (
          <div className="text-gray-500 text-sm">No targets available.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-gray-500 text-left">
              <tr><th className="py-1">Target</th><th>Owner</th><th>Format</th><th></th></tr>
            </thead>
            <tbody>
              {targets.map(t => (
                <tr key={t.target} className="border-t border-gray-800">
                  <td className="py-2 font-mono">{t.target}</td>
                  <td className="text-gray-400">{t.owner_stage}</td>
                  <td>
                    <select
                      value={fmt[t.target] ?? t.formats[0]}
                      onChange={e => setFmt({ ...fmt, [t.target]: e.target.value })}
                      className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs"
                    >
                      {t.formats.map(f => <option key={f} value={f}>{f}</option>)}
                    </select>
                  </td>
                  <td className="text-right">
                    <button
                      disabled={busy !== null}
                      onClick={() => run(`target:${t.target}`, () =>
                        exportTarget(slug, { name: t.target, format: fmt[t.target] ?? t.formats[0], run_id: runId }))}
                      className="px-3 py-1 text-sm text-gray-300 hover:text-white border border-gray-700 hover:border-gray-500 disabled:opacity-50 rounded"
                    >
                      {busy === `target:${t.target}` ? '…' : 'Export'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
