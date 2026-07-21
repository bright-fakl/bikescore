import { useMemo, useState } from 'react'
import { addScenarioAttribute, updateScenarioAttribute } from '../api/client'
import RuleBuilder from '../pages/RuleBuilder'
import type { ScenarioAttributeInfo, TerseDecisionDoc } from '../api/types'

interface Props {
  scenarioName: string
  initial?: ScenarioAttributeInfo
  onSave: () => void
  onCancel: () => void
}

// Two attribute kinds (Phase 35g): a `primary` raw-OSM-tag load (no decision) and a
// `computed` DSL DecisionAttribute (rule-builder). The kind is chosen here and drives
// which fields are sent — a primary sends `osm_tag` (never `compute`) and vice-versa.
type AttributeKind = 'primary' | 'computed'

// A fresh computed attribute starts with one empty pass; the user adds rules with the
// builder's "+ rule" button (keyed by the attribute name via `outputFields`).
function emptyCompute(): TerseDecisionDoc {
  return { name: 'attribute', passes: [{ name: 'main', rules: [] }] }
}

// The stored `compute` is the terse authored form (Phase 35m — passes carrying
// `rules`, not a compiled `table`), which the RuleBuilder edits directly. Guard
// against legacy/empty payloads.
function seedCompute(initial?: ScenarioAttributeInfo): TerseDecisionDoc {
  const c = initial?.compute as TerseDecisionDoc | undefined
  if (c && Array.isArray(c.passes) && c.passes.length > 0 && c.passes.every(p => Array.isArray(p.rules))) {
    return JSON.parse(JSON.stringify(c))
  }
  return emptyCompute()
}

// An existing attribute carrying `osm_tag` is a primary; otherwise it is computed.
function initialKind(initial?: ScenarioAttributeInfo): AttributeKind {
  return initial?.osm_tag != null ? 'primary' : 'computed'
}

export default function ScenarioAttributeEditor({ scenarioName, initial, onSave, onCancel }: Props) {
  const [kind, setKind] = useState<AttributeKind>(() => initialKind(initial))
  const [name, setName] = useState(initial?.name ?? '')
  const [osmTag, setOsmTag] = useState(initial?.osm_tag ?? '')
  const [extraTags, setExtraTags] = useState((initial?.extra_tags ?? []).join(', '))
  const [after, setAfter] = useState((initial?.after ?? []).join(', '))
  const [description, setDescription] = useState(initial?.description ?? '')
  const [persist, setPersist] = useState(initial?.persist ?? true)
  const [compute, setCompute] = useState<TerseDecisionDoc>(() => seedCompute(initial))
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Output columns this computed attribute produces drive the builder's "+ rule" default
  // (the set key). Existing rules keep their keys; a brand-new attribute keys its
  // first rule on the attribute name, the natural column-name convention.
  const outputFields = useMemo(() => {
    const keys = new Set<string>()
    // Recurse the rule tree (Phase 36g — rules may nest under scope blocks).
    const walk = (rules: { set?: Record<string, unknown>; rules?: unknown[] }[]) =>
      rules.forEach(r => {
        Object.keys(r.set ?? {}).forEach(k => keys.add(k))
        if (Array.isArray(r.rules)) walk(r.rules as typeof rules)
      })
    compute.passes.forEach(p => walk(p.rules))
    if (keys.size) return [...keys]
    return [name.trim() || 'value']
  }, [compute, name])

  async function handleSave() {
    setError(null)

    const splitCsv = (s: string) => s.split(',').map(x => x.trim()).filter(Boolean)
    // Send exactly the fields the chosen kind owns: a primary carries `osm_tag` and no
    // `compute` (it must never round-trip an empty decision — that would destroy the
    // raw-tag load); a computed attribute carries `compute` and `extra_tags`.
    const body =
      kind === 'primary'
        ? {
            name,
            osm_tag: osmTag.trim(),
            extra_tags: [],
            after: splitCsv(after),
            description: description || undefined,
            persist,
          }
        : {
            name,
            extra_tags: splitCsv(extraTags),
            after: splitCsv(after),
            description: description || undefined,
            compute,
            persist,
          }

    setSaving(true)
    try {
      if (initial) {
        await updateScenarioAttribute(scenarioName, initial.name, body)
      } else {
        await addScenarioAttribute(scenarioName, body)
      }
      onSave()
    } catch (e) {
      setError((e as Error).message ?? String(e))
    } finally {
      setSaving(false)
    }
  }

  const isEditing = !!initial
  const canSave = name.trim() !== '' && (kind === 'computed' || osmTag.trim() !== '')

  return (
    <div className="mt-3 bg-gray-950 border border-gray-800 rounded p-3 space-y-3">
      <div className="text-xs font-semibold text-gray-300">
        {isEditing ? `Edit attribute: ${initial.name}` : 'Add attribute'}
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-900/20 border border-red-800 rounded px-2 py-1.5">
          {error}
        </div>
      )}

      <div>
        <label className="text-[10px] text-gray-500 block mb-0.5">Kind</label>
        <div className="flex gap-1" role="radiogroup" aria-label="attribute-kind">
          {(['primary', 'computed'] as AttributeKind[]).map(k => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={kind === k}
              aria-label={`attribute-kind-${k}`}
              onClick={() => setKind(k)}
              className={`px-2.5 py-1 text-xs rounded border ${
                kind === k
                  ? 'bg-blue-600 border-blue-500 text-white'
                  : 'bg-gray-800 border-gray-700 text-gray-400 hover:text-white'
              }`}
            >
              {k === 'primary' ? 'Primary (raw OSM tag)' : 'Computed (rules)'}
            </button>
          ))}
        </div>
        <div className="text-[10px] text-gray-600 mt-0.5">
          {kind === 'primary'
            ? 'Loads a raw OSM tag directly as a column — no decision.'
            : 'Computes a column from a structured rule table.'}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="col-span-2">
          <label className="text-[10px] text-gray-500 block mb-0.5">Name</label>
          <input
            aria-label="attribute-name"
            className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white font-mono"
            placeholder="my_attribute"
            value={name}
            onChange={e => setName(e.target.value)}
            disabled={isEditing}
          />
          {isEditing && (
            <div className="text-[10px] text-gray-600 mt-0.5">
              Name cannot be changed. Delete and re-add to rename.
            </div>
          )}
        </div>

        {kind === 'primary' && (
          <div className="col-span-2">
            <label className="text-[10px] text-gray-500 block mb-0.5">OSM tag</label>
            <input
              aria-label="attribute-osm-tag"
              className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white font-mono"
              placeholder="surface"
              value={osmTag}
              onChange={e => setOsmTag(e.target.value)}
            />
            <div className="text-[10px] text-gray-600 mt-0.5">
              The raw OSM tag Parse loads into the column above.
            </div>
          </div>
        )}

        <div className="col-span-2">
          <label className="text-[10px] text-gray-500 block mb-0.5">Description</label>
          <input
            aria-label="attribute-description"
            className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white"
            placeholder="Optional description"
            value={description}
            onChange={e => setDescription(e.target.value)}
          />
        </div>

        <div className="col-span-2">
          <label className="flex items-center gap-2 text-xs text-gray-300">
            <input
              type="checkbox"
              aria-label="attribute-persist"
              checked={persist}
              onChange={e => setPersist(e.target.checked)}
            />
            Persist to stage output
            <span className="text-[10px] text-gray-500">
              (uncheck for an internal scratch column consumed only within the stage)
            </span>
          </label>
        </div>

        {kind === 'computed' && (
          <div>
            <label className="text-[10px] text-gray-500 block mb-0.5">Extra tags (comma-separated)</label>
            <input
              aria-label="attribute-extra-tags"
              className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white font-mono"
              placeholder="maxspeed, lanes"
              value={extraTags}
              onChange={e => setExtraTags(e.target.value)}
            />
          </div>
        )}

        <div className={kind === 'computed' ? '' : 'col-span-2'}>
          <label className="text-[10px] text-gray-500 block mb-0.5">After (comma-separated attribute names)</label>
          <input
            aria-label="attribute-after"
            className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white font-mono"
            placeholder="other_attribute"
            value={after}
            onChange={e => setAfter(e.target.value)}
          />
        </div>
      </div>

      {kind === 'computed' && (
        <div>
          <label className="text-[10px] text-gray-500 block mb-1">
            Compute (structured rule-builder) — set the column(s) this attribute produces
          </label>
          <div className="bg-gray-900/40 border border-gray-800 rounded p-2">
            <RuleBuilder
              embedded
              decision={compute}
              onDecisionChange={setCompute}
              outputFields={outputFields}
            />
          </div>
        </div>
      )}

      <div className="flex justify-end gap-2">
        <button
          onClick={onCancel}
          className="px-3 py-1.5 text-xs text-gray-400 hover:text-white"
        >
          Cancel
        </button>
        <button
          onClick={handleSave}
          disabled={saving || !canSave}
          className="px-4 py-1.5 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
        >
          {saving ? 'Saving…' : isEditing ? 'Update' : 'Add attribute'}
        </button>
      </div>
    </div>
  )
}
