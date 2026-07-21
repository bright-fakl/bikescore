import { useEffect, useState } from 'react'
import { getScenarioAttributesEffective } from '../api/client'
import type { ScenarioAttributeInfo, ScenarioAttributeEffective } from '../api/types'

interface Props {
  scenarioName: string
  isReadOnly: boolean
  refreshKey: number
  onAdd: () => void
  onEdit: (feat: ScenarioAttributeInfo) => void
  onRemove: (name: string) => void
}

function OriginBadge({ origin }: { origin: 'inherited' | 'overridden' }) {
  const cls = origin === 'overridden'
    ? 'bg-indigo-900/40 text-indigo-300 border border-indigo-800'
    : 'bg-gray-800 text-gray-500'
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{origin}</span>
}

function TypeBadge({ type }: { type: 'built-in' | 'custom' }) {
  return (
    <span className="text-[10px] px-1.5 py-0.5 rounded bg-gray-800 text-gray-400 font-mono">
      {type}
    </span>
  )
}

export default function ScenarioAttributesList({
  scenarioName,
  isReadOnly,
  refreshKey,
  onAdd,
  onEdit,
  onRemove,
}: Props) {
  const [effective, setEffective] = useState<ScenarioAttributeEffective[]>([])
  const [declared, setDeclared] = useState<ScenarioAttributeInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    getScenarioAttributesEffective(scenarioName)
      .then(r => { setEffective(r.effective); setDeclared(r.declared) })
      .catch(e => setError(String((e as Error).message ?? e)))
      .finally(() => setLoading(false))
  }, [scenarioName, refreshKey])

  if (loading) {
    return <div className="mt-3 text-xs text-gray-600">Loading attributes…</div>
  }

  const declaredByName = new Map(declared.map(d => [d.name, d]))

  return (
    <div className="mt-3 space-y-2">
      <div className="text-xs font-semibold text-gray-400">Way attributes</div>
      <p className="text-[11px] text-gray-500">
        <span className="text-gray-400">Inherited</span> attributes come from the built-in
        foundation; <span className="text-indigo-300">overridden</span> ones are declared by
        this scenario. <code className="text-gray-400">functional_class</code> is a computed
        attribute here; <span className="text-gray-500">internal</span> flags are computed for
        it but not written to the stage output.
      </p>
      {error && <div className="text-xs text-red-400">{error}</div>}

      {effective.length === 0 && (
        <div className="text-xs text-gray-600 italic">No attributes active.</div>
      )}

      <div className="space-y-1">
        {effective.map(feat => {
          const editable = !isReadOnly && feat.origin === 'overridden'
          const payload = declaredByName.get(feat.name)
          return (
            <div
              key={feat.name}
              className="flex items-start justify-between bg-gray-900/60 rounded px-2 py-1.5 gap-2"
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="text-xs font-mono text-gray-200">{feat.name}</span>
                  <OriginBadge origin={feat.origin} />
                  <TypeBadge type={feat.type} />
                  {feat.persist === false && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-gray-800 text-gray-500"
                          title="Computed for in-stage use; not written to the stage output">
                      internal
                    </span>
                  )}
                </div>
                {feat.extra_tags.length > 0 && (
                  <div className="text-[10px] text-gray-600 truncate mt-0.5">
                    tags: {feat.extra_tags.slice(0, 4).join(', ')}
                    {feat.extra_tags.length > 4 && '…'}
                  </div>
                )}
                {feat.description && (
                  <div className="text-[10px] text-gray-500 truncate">{feat.description}</div>
                )}
              </div>
              {editable && payload && (
                <div className="flex gap-1 shrink-0">
                  <button
                    onClick={() => onEdit(payload)}
                    className="px-1.5 py-0.5 text-[10px] text-gray-400 hover:text-white border border-gray-700 rounded"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => {
                      if (confirm(`Remove attribute "${feat.name}"?`)) onRemove(feat.name)
                    }}
                    className="px-1.5 py-0.5 text-[10px] text-red-400 hover:text-red-200 border border-red-900 rounded"
                  >
                    Remove
                  </button>
                </div>
              )}
            </div>
          )
        })}
      </div>

      {!isReadOnly && (
        <button
          onClick={onAdd}
          className="mt-1 text-xs text-blue-400 hover:text-blue-200 border border-blue-800 rounded px-2 py-1"
        >
          + Add / override attribute
        </button>
      )}
    </div>
  )
}
