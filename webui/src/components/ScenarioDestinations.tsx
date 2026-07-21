import { useEffect, useState } from 'react'
import {
  listDestinationCatalogs, getScenarioDestinationsTop, setScenarioDestinationsTop,
} from '../api/client'
import type { DestinationCatalog, ScenarioDestEffective, ScenarioDestinationsBody } from '../api/types'

interface Props {
  // Scenario-scoped (Phase 34l): no city slug — reads/writes the top-level
  // /scenarios/{name}/destinations endpoints.
  scenarioName: string
  isReadOnly: boolean
}

export default function ScenarioDestinations({ scenarioName, isReadOnly }: Props) {
  const [catalogs, setCatalogs] = useState<DestinationCatalog[]>([])
  const [effective, setEffective] = useState<ScenarioDestEffective[]>([])
  const [mode, setMode] = useState<'inherit' | 'catalog'>('inherit')
  const [selectedCatalog, setSelectedCatalog] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true)
    try {
      const [cats, dest] = await Promise.all([
        listDestinationCatalogs().catch(() => []),
        getScenarioDestinationsTop(scenarioName),
      ])
      setCatalogs(cats)
      setEffective(dest.effective)
      if (typeof dest.declared === 'string') {
        setMode('catalog')
        setSelectedCatalog(dest.declared)
      } else {
        setMode('inherit')
        setSelectedCatalog('')
      }
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [scenarioName])

  async function save(body: ScenarioDestinationsBody) {
    setSaving(true)
    setError(null)
    try {
      await setScenarioDestinationsTop(scenarioName, body)
      await load()
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSaving(false)
    }
  }

  function handleModeChange(next: 'inherit' | 'catalog') {
    setMode(next)
    if (next === 'inherit') {
      save({ catalog: null, replace: null, types: null })
    } else if (next === 'catalog' && selectedCatalog) {
      save({ catalog: selectedCatalog })
    }
  }

  function handleCatalogChange(name: string) {
    setSelectedCatalog(name)
    if (name) save({ catalog: name })
  }

  if (loading) {
    return <div className="mt-3 text-xs text-gray-600">Loading destinations…</div>
  }

  return (
    <div className="mt-3 space-y-2">
      <div className="text-xs font-semibold text-gray-400">Destinations</div>
      {error && <div className="text-xs text-red-400">{error}</div>}

      {!isReadOnly && (
        <>
          <div className="flex gap-3 text-xs">
            <label className="flex items-center gap-1 cursor-pointer">
              <input
                type="radio"
                name={`dest-mode-${scenarioName}`}
                checked={mode === 'inherit'}
                onChange={() => handleModeChange('inherit')}
                disabled={saving}
              />
              <span className="text-gray-300">Inherit (built-in default)</span>
            </label>
            <label className="flex items-center gap-1 cursor-pointer">
              <input
                type="radio"
                name={`dest-mode-${scenarioName}`}
                checked={mode === 'catalog'}
                onChange={() => handleModeChange('catalog')}
                disabled={saving}
              />
              <span className="text-gray-300">Catalog</span>
            </label>
          </div>

          {mode === 'catalog' && (
            <select
              aria-label={`destination-catalog-${scenarioName}`}
              className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-full"
              value={selectedCatalog}
              onChange={e => handleCatalogChange(e.target.value)}
              disabled={saving}
            >
              <option value="">select catalog…</option>
              {catalogs.map(c => (
                <option key={c.name} value={c.name}>
                  {c.name} [{c.source}] ({c.type_count} types)
                </option>
              ))}
            </select>
          )}
        </>
      )}

      {isReadOnly && (
        <div className="text-[10px] text-gray-600">read-only (bundled scenario)</div>
      )}

      <div>
        <div className="flex items-center gap-2 mb-1">
          <span className="text-[10px] text-gray-500 uppercase font-semibold">
            Effective destinations ({effective.length})
          </span>
          <span className={`text-[10px] px-1.5 py-0.5 rounded ${
            mode === 'catalog'
              ? 'bg-indigo-900/40 text-indigo-300 border border-indigo-800'
              : 'bg-gray-800 text-gray-500'
          }`}>
            {mode === 'catalog' ? 'overridden' : 'inherited'}
          </span>
        </div>
        {effective.length === 0 ? (
          <div className="text-xs text-gray-600 italic">No destination types active.</div>
        ) : (
          <div className="grid grid-cols-2 gap-x-3 gap-y-0.5">
            {effective.map(d => (
              <div key={d.name} className="flex items-center gap-1.5 text-[11px]">
                <span className={`font-mono ${d.enabled ? 'text-gray-300' : 'text-gray-600 line-through'}`}>{d.name}</span>
                <span className="text-gray-600">·</span>
                <span className="text-gray-500">{d.category}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
