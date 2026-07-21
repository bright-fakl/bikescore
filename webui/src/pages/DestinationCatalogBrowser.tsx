import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  listDestinationCatalogs, getDestinationCatalogForEdit, deleteDestinationCatalog,
} from '../api/client'
import type { CatalogDetail, DestinationCatalog } from '../api/types'
import DestinationCatalogEditor from '../components/DestinationCatalogEditor'

function SourceBadge({ source }: { source: string }) {
  const cls =
    source === 'bundled'
      ? 'bg-indigo-900/40 text-indigo-300 border border-indigo-800'
      : source === 'city'
        ? 'bg-green-900/40 text-green-300 border border-green-800'
        : 'bg-gray-800 text-gray-400'
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{source}</span>
}

// create = New/Copy modal (initial=null blank, or a seed to copy); edit = replace.
type EditState =
  | { mode: 'create'; initial: CatalogDetail | null }
  | { mode: 'edit'; initial: CatalogDetail }
  | null

export default function DestinationCatalogBrowser() {
  const [catalogs, setCatalogs] = useState<DestinationCatalog[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [edit, setEdit] = useState<EditState>(null)

  function load() {
    setLoading(true)
    listDestinationCatalogs()
      .then(setCatalogs)
      .catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [])

  /** First "{base}-copy[-N]" name not already taken by any catalog. */
  function uniqueCopyName(base: string): string {
    const taken = new Set(catalogs.map(c => c.name))
    let candidate = `${base}-copy`
    let n = 2
    while (taken.has(candidate)) candidate = `${base}-copy-${n++}`
    return candidate
  }

  async function openEdit(name: string) {
    setError(null)
    try {
      setEdit({ mode: 'edit', initial: await getDestinationCatalogForEdit(name) })
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  async function openCopy(name: string) {
    setError(null)
    try {
      const detail = await getDestinationCatalogForEdit(name)
      setEdit({
        mode: 'create',
        initial: { ...detail, name: uniqueCopyName(name), source: 'project', editable: true },
      })
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  async function onDelete(name: string) {
    if (!window.confirm(`Delete catalog "${name}"? This cannot be undone.`)) return
    setError(null)
    try {
      await deleteDestinationCatalog(name)
      load()
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  if (loading) return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center text-gray-500">
      Loading catalogs…
    </div>
  )

  const bySource = {
    bundled: catalogs.filter(c => c.source === 'bundled'),
    project: catalogs.filter(c => c.source === 'project'),
    city: catalogs.filter(c => c.source === 'city'),
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 p-6">
      <div className="max-w-3xl mx-auto">
        <div className="text-xs text-gray-500 mb-3">
          <Link to="/" className="hover:text-gray-300">Project</Link>
          <span className="mx-1.5">›</span>
          <span className="text-gray-300">Destination catalogs</span>
        </div>

        <div className="flex items-center mb-6">
          <h1 className="text-xl font-semibold">Destination catalogs</h1>
          <span className="ml-2 text-xs text-gray-600">global · bundled + project-level</span>
          <button
            onClick={() => setEdit({ mode: 'create', initial: null })}
            className="ml-auto px-3 py-1 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded"
          >
            + New catalog
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-900/40 border border-red-700 rounded text-red-200 text-sm">
            {error}
          </div>
        )}

        {catalogs.length === 0 && !error && (
          <div className="text-gray-600 text-sm italic">No catalogs found.</div>
        )}

        {(['bundled', 'project', 'city'] as const)
          .filter(src => bySource[src].length > 0)
          .map(src => (
            <div key={src} className="mb-6">
              <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                {src}
              </div>
              <div className="space-y-1.5">
                {bySource[src].map(c => (
                  <div
                    key={c.name}
                    className="bg-gray-900 border border-gray-800 rounded px-4 py-3 flex items-center gap-3"
                  >
                    <span className="font-mono text-sm text-gray-200 flex-1">{c.name}</span>
                    <SourceBadge source={c.source} />
                    <span className="text-xs text-gray-500">
                      {c.type_count} {c.type_count === 1 ? 'type' : 'types'}
                    </span>
                    {/* Copy works on any catalog (incl. bundled) → a new editable one. */}
                    <button
                      onClick={() => openCopy(c.name)}
                      className="text-xs text-gray-400 hover:text-white"
                    >
                      Copy
                    </button>
                    {c.source !== 'bundled' && (
                      <>
                        <button
                          onClick={() => openEdit(c.name)}
                          className="text-xs text-gray-400 hover:text-white"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => onDelete(c.name)}
                          className="text-xs text-gray-600 hover:text-red-400"
                        >
                          Delete
                        </button>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}

        <div className="mt-8 text-xs text-gray-600">
          Bundled catalogs are read-only — use <span className="text-gray-400">Copy</span> to start
          an editable project catalog from one. City-scoped catalogs appear when accessed from a
          city's config page.
        </div>
      </div>

      {edit !== null && (
        <DestinationCatalogEditor
          mode={edit.mode}
          initial={edit.initial}
          onClose={() => setEdit(null)}
          onSaved={() => { setEdit(null); load() }}
        />
      )}
    </div>
  )
}
