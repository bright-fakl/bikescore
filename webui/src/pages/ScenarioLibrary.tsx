import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  listScenarios, getScenario, createScenario, editScenario, deleteScenario,
} from '../api/client'
import type { ScenarioInfo } from '../api/types'

function TypeBadge({ type }: { type?: string }) {
  const t = type ?? 'sparse'
  const cls = t === 'complete'
    ? 'bg-emerald-900/40 text-emerald-300 border border-emerald-800'
    : 'bg-gray-800 text-gray-400'
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{t}</span>
}

function SourceBadge({ source }: { source: string }) {
  const cls = source === 'builtin'
    ? 'bg-indigo-900/40 text-indigo-300 border border-indigo-800'
    : 'bg-gray-800 text-gray-400'
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{source}</span>
}

export default function ScenarioLibrary() {
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [contents, setContents] = useState<Record<string, string>>({})
  const [expanded, setExpanded] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [editing, setEditing] = useState<{ name: string; content: string; isNew: boolean; base?: string } | null>(null)

  async function refresh() {
    try { setScenarios(await listScenarios()) }
    catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setLoading(false) }
  }
  useEffect(() => { refresh() }, [])

  async function act(label: string, fn: () => Promise<void>) {
    setError(null); setMsg(null)
    try { await fn(); setMsg(label); await refresh() }
    catch (e) { setError(String((e as Error).message ?? e)) }
  }

  async function toggle(name: string) {
    if (expanded === name) { setExpanded(null); return }
    setExpanded(name)
    if (!(name in contents)) {
      const c = await getScenario(name)
      setContents(prev => ({ ...prev, [name]: c.content }))
    }
  }

  async function openEdit(name: string, isNew: boolean) {
    const c = isNew ? '' : (name in contents ? contents[name] : (await getScenario(name)).content)
    setEditing({ name: isNew ? '' : name, content: c, isNew })
  }

  async function copyBuiltin(name: string) {
    const raw = await getScenario(name)
    setEditing({ name: `${name}-copy`, content: raw.content, isNew: true, base: name })
  }

  async function saveEdit() {
    if (!editing) return
    const { name, content, isNew, base } = editing
    await act(isNew ? `Created "${name}"` : `Saved "${name}"`, async () => {
      if (isNew) await createScenario({ name, content, base })
      else await editScenario(name, content)
    })
    setContents(prev => ({ ...prev, [name]: content }))
    setEditing(null)
  }

  if (loading) return <div className="min-h-screen bg-gray-950 flex items-center justify-center text-gray-500">Loading scenarios…</div>

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 p-6">
      <div className="max-w-4xl mx-auto">
        <div className="text-xs text-gray-500 mb-3">
          <Link to="/" className="hover:text-gray-300">Project</Link>
          <span className="mx-1.5">›</span>
          <span className="text-gray-300">Scenario library</span>
        </div>
        <div className="flex items-center mb-2">
          <h1 className="text-xl font-semibold">Scenario library</h1>
          <span className="ml-2 text-xs text-gray-600">global · shared across cities</span>
          <div className="ml-auto flex gap-2">
            <button
              onClick={() => openEdit('', true)}
              className="px-3 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded"
            >
              New scenario
            </button>
          </div>
        </div>
        <p className="text-xs text-gray-600 mb-4">
          Open a user scenario to edit its rules, attributes, destinations and config; built-in
          scenarios are read-only — use <span className="text-gray-400">Copy</span> to make an
          editable version. To apply a scenario to a city, go to the city's config and add it to the stack.
        </p>

        {error && <div className="mb-4 p-3 bg-red-900/40 border border-red-700 rounded text-red-200 text-sm">{error}</div>}
        {msg && <div className="mb-4 p-3 bg-green-900/30 border border-green-800 rounded text-green-200 text-sm">{msg}</div>}

        <div className="space-y-2">
          {scenarios.map(s => (
            <div key={`${s.source}:${s.name}`} className="bg-gray-900 border border-gray-800 rounded">
              <div className="flex items-center gap-2 px-3 py-2">
                <button onClick={() => toggle(s.name)} className="text-gray-500 hover:text-white text-xs w-4">{expanded === s.name ? '▾' : '▸'}</button>
                <Link to={`/_/scenarios/${encodeURIComponent(s.name)}`} className="font-mono text-sm text-gray-200 hover:text-white">{s.name}</Link>
                {s.default && <span className="text-[10px] bg-green-900/40 text-green-300 border border-green-800 px-1.5 py-0.5 rounded">default</span>}
                <SourceBadge source={s.source} />
                <TypeBadge type={s.type} />
                {s.description && <span className="text-xs text-gray-500 truncate">{s.description.slice(0, 60)}</span>}
                <div className="ml-auto flex gap-1.5 whitespace-nowrap">
                  <Link to={`/_/scenarios/${encodeURIComponent(s.name)}`} className="px-2 py-1 text-xs text-blue-300 hover:text-blue-100 border border-blue-800 rounded">{s.source !== 'user' ? 'View' : 'Open editor'}</Link>
                  {s.source !== 'user'
                    ? <button onClick={() => copyBuiltin(s.name)} className="px-2 py-1 text-xs text-gray-300 hover:text-white border border-gray-700 rounded">Copy</button>
                    : <>
                        <button onClick={() => openEdit(s.name, false)} className="px-2 py-1 text-xs text-gray-300 hover:text-white border border-gray-700 rounded">Edit</button>
                        <button onClick={() => { if (confirm(`Delete "${s.name}"?`)) act(`Deleted "${s.name}"`, () => deleteScenario(s.name)) }} className="px-2 py-1 text-xs text-red-300 hover:text-red-100 border border-red-800 rounded">Delete</button>
                      </>
                  }
                </div>
              </div>
              {expanded === s.name && (
                <div className="px-3 pb-3 border-t border-gray-800/60">
                  <pre className="text-xs whitespace-pre-wrap font-mono text-gray-400 bg-gray-950 rounded p-2 mt-2 max-h-48 overflow-auto">{contents[s.name] ?? '…'}</pre>
                  <Link to={`/_/scenarios/${encodeURIComponent(s.name)}`} className="inline-block mt-2 text-xs text-blue-400 hover:text-blue-200">{s.source !== 'user' ? 'View structured →' : 'Open structured editor →'}</Link>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {editing && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center p-8 z-50" onClick={() => setEditing(null)}>
          <div className="bg-gray-900 border border-gray-700 rounded max-w-2xl w-full p-4 space-y-3" onClick={e => e.stopPropagation()}>
            <div className="font-semibold text-white">{editing.isNew ? 'New scenario' : `Edit ${editing.name}`}</div>
            {editing.isNew && (
              <input
                aria-label="scenario-name"
                className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white font-mono"
                placeholder="scenario-name"
                value={editing.name}
                onChange={e => setEditing({ ...editing, name: e.target.value })}
              />
            )}
            <textarea
              aria-label="scenario-content"
              className="w-full h-72 bg-gray-950 border border-gray-700 rounded px-3 py-2 text-xs font-mono text-gray-200"
              placeholder={'type: sparse\nimputation:\n  city_default_speed: 25\n'}
              value={editing.content}
              onChange={e => setEditing({ ...editing, content: e.target.value })}
              spellCheck={false}
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setEditing(null)} className="px-3 py-1.5 text-sm text-gray-400 hover:text-white">Cancel</button>
              <button
                onClick={saveEdit}
                disabled={editing.isNew && !editing.name.trim()}
                className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
