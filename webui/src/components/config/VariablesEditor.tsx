import { useState } from 'react'
import type { SaveTarget } from './common'
import { SectionFrame, useSectionSave, coerceScalar, scalarToInput } from './common'

interface Props {
  target: SaveTarget
  variables: Record<string, unknown>
  overridden?: boolean
  isReadOnly?: boolean
  onSaved?: () => void
  /** Phase 35h: $var: referenced but not declared here -> "Add to variables" offer. */
  undeclared?: Record<string, string[]>
  /** Phase 35h: declared-but-null variables (advisory). */
  nullVars?: Record<string, string[]>
  /** Phase 35h (city config): override variables no rule/attribute references. */
  orphans?: string[]
}

interface Row { key: string; value: string }

/** Add/remove/edit rows for the free-form user-defined variables ($var:, 34c). */
export default function VariablesEditor({
  target, variables, overridden, isReadOnly, onSaved,
  undeclared, nullVars, orphans,
}: Props) {
  const [rows, setRows] = useState<Row[]>(
    Object.entries(variables).map(([k, v]) => ({ key: k, value: scalarToInput(v) })),
  )
  const { saving, error, msg, save } = useSectionSave(target, onSaved)

  // Reject empty/duplicate keys client-side; values are free-form (string/number).
  const keys = rows.map(r => r.key.trim())
  const valid = keys.every(k => k !== '') && new Set(keys).size === keys.length

  function rowsToOut(rs: Row[]): Record<string, unknown> {
    const out: Record<string, unknown> = {}
    for (const r of rs) out[r.key.trim()] = coerceScalar(r.value)
    return out
  }

  function onSave() {
    save({ variables: rowsToOut(rows) })
  }

  // Declare an undeclared $var: — the explicit click is the only thing that persists it
  // (never auto-created). Appends an empty-valued row and saves it in one action.
  function addVariable(varName: string) {
    if (rows.some(r => r.key.trim() === varName)) return
    const next = [...rows, { key: varName, value: '' }]
    setRows(next)
    save({ variables: rowsToOut(next) })
  }

  const undeclaredEntries = Object.entries(undeclared ?? {})
  const nullEntries = Object.entries(nullVars ?? {})

  return (
    <SectionFrame
      title="Variables"
      overridden={overridden}
      isReadOnly={isReadOnly}
      saving={saving}
      error={error}
      msg={msg}
      canSave={valid}
      onSave={onSave}
    >
      {undeclaredEntries.length > 0 && (
        <div className="mb-2 rounded border border-amber-700/60 bg-amber-900/20 p-2 space-y-1">
          <div className="text-xs text-amber-300 font-medium">
            Referenced but not declared:
          </div>
          {undeclaredEntries.map(([varName, sources]) => (
            <div key={varName} className="flex items-center gap-2 text-xs">
              <code className="text-amber-200">$var:{varName}</code>
              <span className="text-gray-500 truncate">used by {sources.join(', ')}</span>
              {!isReadOnly && (
                <button
                  aria-label={`add-var-${varName}`}
                  className="ml-auto px-2 py-0.5 border border-amber-600 rounded text-amber-200 hover:text-white shrink-0"
                  onClick={() => addVariable(varName)}
                >
                  Add to variables
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {nullEntries.length > 0 && (
        <div className="mb-2 text-xs text-gray-500">
          Declared but null (rules referencing these are skipped):{' '}
          {nullEntries.map(([k]) => k).join(', ')}
        </div>
      )}
      {orphans && orphans.length > 0 && (
        <div className="mb-2 text-xs text-gray-500">
          Override has no effect — no rule references:{' '}
          <span className="text-amber-300">{orphans.join(', ')}</span>
        </div>
      )}
      <div className="space-y-1.5">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center gap-2">
            <input
              aria-label={`var-key-${i}`}
              placeholder="name"
              className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono w-48"
              value={r.key}
              disabled={isReadOnly}
              onChange={e => setRows(rs => rs.map((x, j) => j === i ? { ...x, key: e.target.value } : x))}
            />
            <span className="text-gray-600">=</span>
            <input
              aria-label={`var-value-${i}`}
              placeholder="value"
              className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-40"
              value={r.value}
              disabled={isReadOnly}
              onChange={e => setRows(rs => rs.map((x, j) => j === i ? { ...x, value: e.target.value } : x))}
            />
            {!isReadOnly && (
              <button
                aria-label={`remove-var-${i}`}
                className="text-xs text-gray-600 hover:text-red-400"
                onClick={() => setRows(rs => rs.filter((_, j) => j !== i))}
              >
                ✕
              </button>
            )}
          </div>
        ))}
        {rows.length === 0 && <div className="text-xs text-gray-600 italic">No variables.</div>}
      </div>
      {!isReadOnly && (
        <button
          className="px-2 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
          onClick={() => setRows(rs => [...rs, { key: '', value: '' }])}
        >
          + Add variable
        </button>
      )}
      {!valid && <div className="text-xs text-red-400">Keys must be non-empty and unique.</div>}
    </SectionFrame>
  )
}
