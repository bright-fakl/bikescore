import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listPbf, gcPbf, downloadPbf } from '../api/client'
import type { PbfEntry } from '../api/types'

export default function PbfManager() {
  const [entries, setEntries] = useState<PbfEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [region, setRegion] = useState('')
  const [country, setCountry] = useState('')

  async function refresh() {
    try { setEntries(await listPbf()) }
    catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { refresh() }, [])

  async function gc(dry: boolean) {
    setError(null); setMsg(null); setBusy(true)
    try {
      const r = await gcPbf({ dry_run: dry })
      setMsg(r.removed.length === 0
        ? 'No unreferenced PBFs — cache is clean.'
        : `${dry ? 'Would remove' : 'Removed'} ${r.removed.length} file(s) (${r.reclaimed_mb} MB): ${r.removed.join(', ')}`)
      if (!dry) await refresh()
    } catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setBusy(false) }
  }

  async function download() {
    if (!region || !country) return
    setError(null); setMsg(null); setBusy(true)
    try { await downloadPbf({ region, country }); setMsg(`Downloaded ${region}`); await refresh() }
    catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setBusy(false) }
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 p-6">
      <div className="mb-4 text-sm text-gray-400">
        <Link to="/" className="hover:text-gray-200">← Project</Link>
      </div>
      <h1 className="text-xl font-semibold mb-4">PBF Cache</h1>
      {error && <div className="mb-4 p-3 bg-red-900/40 border border-red-700 rounded text-red-200 text-sm">{error}</div>}
      {msg && <div className="mb-4 p-3 bg-gray-900 border border-gray-700 rounded text-gray-200 text-sm">{msg}</div>}

      <div className="flex items-end gap-2 mb-6 flex-wrap">
        <div>
          <label className="block text-xs text-gray-500">Country</label>
          <input value={country} onChange={e => setCountry(e.target.value)} placeholder="united states"
            className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-sm" />
        </div>
        <div>
          <label className="block text-xs text-gray-500">Region</label>
          <input value={region} onChange={e => setRegion(e.target.value)} placeholder="colorado"
            className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-sm" />
        </div>
        <button disabled={busy || !region || !country} onClick={download}
          className="px-3 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded">Download</button>
        <div className="ml-auto space-x-2">
          <button disabled={busy} onClick={() => gc(true)}
            className="px-3 py-1.5 text-sm text-gray-300 hover:text-white border border-gray-700 rounded">GC (dry run)</button>
          <button disabled={busy} onClick={() => { if (confirm('Delete all unreferenced PBFs?')) gc(false) }}
            className="px-3 py-1.5 text-sm text-red-300 hover:text-red-100 border border-red-800 rounded">GC (delete)</button>
        </div>
      </div>

      {loading ? <div className="text-gray-400">Loading…</div> : (
        <table className="w-full text-sm">
          <thead className="text-gray-500 text-left">
            <tr><th className="py-1">File</th><th>Size</th><th>Downloaded</th><th>Source</th></tr>
          </thead>
          <tbody>
            {entries.length === 0 && <tr><td colSpan={4} className="py-3 text-gray-500">Cache is empty.</td></tr>}
            {entries.map(e => (
              <tr key={e.path} className="border-t border-gray-800">
                <td className="py-2 font-mono">{e.name}</td>
                <td>{e.size_mb} MB</td>
                <td className="text-gray-400">{e.downloaded_at ?? '—'}</td>
                <td className="text-gray-500 truncate max-w-md">{e.url ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
