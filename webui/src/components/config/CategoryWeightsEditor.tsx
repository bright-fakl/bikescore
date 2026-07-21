import { useState } from 'react'
import type { SaveTarget } from './common'
import { SectionFrame, useSectionSave } from './common'

interface Props {
  target: SaveTarget
  people: number
  weights: Record<string, number>
  overridden?: boolean
  isReadOnly?: boolean
  onSaved?: () => void
}

/**
 * Per-category weight fields with a live sum-to-100 check (including scoring.people).
 * Categories come from the effective destination registry (the weights map), not a
 * hard-coded list; a novel scoring_category can be added so the server's
 * unknown-category 400 has somewhere to be resolved.
 */
export default function CategoryWeightsEditor({
  target, people, weights, overridden, isReadOnly, onSaved,
}: Props) {
  const [peopleVal, setPeople] = useState(people)
  const [rows, setRows] = useState<Record<string, number>>({ ...weights })
  const [newCat, setNewCat] = useState('')
  const { saving, error, msg, save } = useSectionSave(target, onSaved)

  const total = peopleVal + Object.values(rows).reduce((a, b) => a + (b || 0), 0)
  const balanced = total === 100

  function setWeight(cat: string, raw: string) {
    setRows(r => ({ ...r, [cat]: Number(raw) || 0 }))
  }

  function addCategory() {
    const key = newCat.trim()
    if (!key || key in rows) return
    setRows(r => ({ ...r, [key]: 0 }))
    setNewCat('')
  }

  function removeCategory(cat: string) {
    setRows(r => { const next = { ...r }; delete next[cat]; return next })
  }

  return (
    <SectionFrame
      title="Scoring weights"
      overridden={overridden}
      isReadOnly={isReadOnly}
      saving={saving}
      error={error}
      msg={msg}
      canSave={balanced}
      onSave={() => save({ scoring: { people: peopleVal, category_weights: rows } })}
    >
      <div className="space-y-1.5">
        <WeightRow label="people" value={peopleVal} disabled={isReadOnly}
          onChange={v => setPeople(Number(v) || 0)} />
        {Object.keys(rows).sort().map(cat => (
          <WeightRow key={cat} label={cat} value={rows[cat]} disabled={isReadOnly}
            onChange={v => setWeight(cat, v)} onRemove={() => removeCategory(cat)} />
        ))}
      </div>

      {!isReadOnly && (
        <div className="flex items-center gap-2 pt-1">
          <input
            aria-label="new-category"
            placeholder="add category…"
            className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-40"
            value={newCat}
            onChange={e => setNewCat(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') addCategory() }}
          />
          <button
            onClick={addCategory}
            className="px-2 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
          >
            + Add
          </button>
        </div>
      )}

      <div className={`text-xs font-mono ${balanced ? 'text-green-400' : 'text-red-400'}`}>
        Total: {total} / 100 {balanced ? '✓' : '(must equal 100 to save)'}
      </div>
    </SectionFrame>
  )
}

function WeightRow({
  label, value, disabled, onChange, onRemove,
}: {
  label: string; value: number; disabled?: boolean
  onChange: (v: string) => void; onRemove?: () => void
}) {
  return (
    <div className="flex items-center gap-2">
      <label className="text-xs text-gray-400 font-mono w-40 truncate" title={label}>{label}</label>
      <input
        type="number"
        aria-label={`weight-${label}`}
        className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-24"
        value={value}
        disabled={disabled}
        onChange={e => onChange(e.target.value)}
      />
      {onRemove && !disabled && (
        <button
          onClick={onRemove}
          aria-label={`remove-${label}`}
          className="text-xs text-gray-600 hover:text-red-400"
        >
          ✕
        </button>
      )}
    </div>
  )
}
