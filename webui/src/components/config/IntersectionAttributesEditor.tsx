import { useState } from 'react'
import type { IntersectionAttribute, MatchRow } from '../../api/types'
import type { SaveTarget } from './common'
import { SectionFrame, useSectionSave } from './common'

/**
 * The stress-consumed intersection attributes (M7/D5) are mandated-presence: the stress
 * model consumes these columns and BNAConfig.validate() 400s if one is absent or disabled.
 * Which attributes are mandated is owned by core (STRESS_REQUIRED_ATTRIBUTES) and published
 * per-attribute by the server as `required` (index §8.2) — the client never re-declares the
 * set. Their matcher definitions stay editable; delete/disable/rename are locked client-side.
 */

/** Matcher values are tag strings or numbers (not booleans), unlike config scalars. */
function tagScalar(raw: string): string | number {
  const t = raw.trim()
  if (t !== '' && !Number.isNaN(Number(t))) return Number(t)
  return raw
}

interface Props {
  target: SaveTarget
  attributes: IntersectionAttribute[]
  overridden?: boolean
  isReadOnly?: boolean
  onSaved?: () => void
}

// Editable mirror of one matcher: rows are OR'd, cells within a row are AND'd.
interface Cell { tag: string; value: string }
interface Attr { name: string; enabled: boolean; rows: Cell[][]; required: boolean }

/** value encoding: null → '' (present), '!' (absent), list → 'a,b', scalar → as-is. */
function encodeVal(v: MatchRow[string]): string {
  if (v === null || v === undefined) return ''
  if (Array.isArray(v)) return v.join(',')
  return String(v)
}
function decodeVal(s: string): MatchRow[string] {
  const t = s.trim()
  if (t === '') return null
  if (t === '!') return '!'
  if (t.includes(',')) return t.split(',').map(x => tagScalar(x.trim()))
  return tagScalar(t)
}

function toAttr(a: IntersectionAttribute): Attr {
  return {
    name: a.name,
    enabled: a.enabled,
    required: a.required ?? false,
    rows: (a.match ?? []).map(row =>
      Object.entries(row).map(([tag, val]) => ({ tag, value: encodeVal(val) })),
    ),
  }
}
function fromAttr(a: Attr): IntersectionAttribute {
  return {
    name: a.name.trim(),
    enabled: a.enabled,
    match: a.rows.map(cells => {
      const row: MatchRow = {}
      for (const c of cells) {
        const tag = c.tag.trim()
        if (tag) row[tag] = decodeVal(c.value)
      }
      return row
    }),
  }
}

/**
 * List editor for intersection_attributes (34h). Each attribute is a name + a node
 * matcher (rows OR'd, tag=value cells AND'd within a row) + enabled toggle. The four
 * server-declared required attributes are mandated-presence
 * (M7/D5): their matcher rows stay fully editable, but delete/disable/rename are
 * locked client-side and they carry a "required" badge — the server 400s if one is
 * removed or disabled anyway.
 */
export default function IntersectionAttributesEditor({
  target, attributes, overridden, isReadOnly, onSaved,
}: Props) {
  const [attrs, setAttrs] = useState<Attr[]>(attributes.map(toAttr))
  const { saving, error, msg, save } = useSectionSave(target, onSaved)

  const valid = attrs.every(a => a.name.trim() !== '')

  function update(i: number, fn: (a: Attr) => Attr) {
    setAttrs(as => as.map((a, j) => j === i ? fn(a) : a))
  }

  return (
    <SectionFrame
      title="Intersection attributes"
      overridden={overridden}
      isReadOnly={isReadOnly}
      saving={saving}
      error={error}
      msg={msg}
      canSave={valid}
      onSave={() => save({ intersection_attributes: attrs.map(fromAttr) })}
    >
      <p className="text-[11px] text-gray-500">
        Each attribute tags a node when its OSM tags match any row. A blank value means the
        tag is present; <code className="text-gray-400">!</code> means absent; commas make a list.
        The <span className="text-amber-400">required</span> attributes are consumed by the
        stress model and cannot be deleted or disabled; their matchers stay editable.
      </p>
      <div className="space-y-3">
        {attrs.map((a, i) => {
          const required = a.required
          return (
          <div key={i} className="border border-gray-800 rounded p-2.5 space-y-2">
            <div className="flex items-center gap-2">
              <input
                aria-label={`attr-name-${i}`}
                className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono w-40"
                value={a.name}
                disabled={isReadOnly || required}
                onChange={e => update(i, x => ({ ...x, name: e.target.value }))}
              />
              <label className="flex items-center gap-1 text-[11px] text-gray-400">
                <input
                  type="checkbox"
                  aria-label={`attr-enabled-${i}`}
                  checked={a.enabled}
                  disabled={isReadOnly || required}
                  onChange={e => update(i, x => ({ ...x, enabled: e.target.checked }))}
                />
                enabled
              </label>
              {required && (
                <span
                  aria-label={`attr-required-${i}`}
                  className="text-[10px] uppercase tracking-wide text-amber-400 border border-amber-700/50 rounded px-1.5 py-0.5"
                >
                  required
                </span>
              )}
              {!isReadOnly && !required && (
                <button
                  aria-label={`remove-attr-${i}`}
                  className="ml-auto text-xs text-gray-600 hover:text-red-400"
                  onClick={() => setAttrs(as => as.filter((_, j) => j !== i))}
                >
                  Delete
                </button>
              )}
            </div>

            {a.rows.map((cells, ri) => (
              <div key={ri} className="flex flex-wrap items-center gap-1.5 pl-2">
                {ri > 0 && <span className="text-[10px] text-gray-600 uppercase">or</span>}
                {cells.map((c, ci) => (
                  <span key={ci} className="flex items-center gap-1">
                    <input
                      aria-label={`attr-${i}-row-${ri}-tag-${ci}`}
                      placeholder="tag"
                      className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-[11px] text-white font-mono w-28"
                      value={c.tag}
                      disabled={isReadOnly}
                      onChange={e => update(i, x => ({
                        ...x,
                        rows: x.rows.map((rw, rj) => rj === ri
                          ? rw.map((cc, cj) => cj === ci ? { ...cc, tag: e.target.value } : cc) : rw),
                      }))}
                    />
                    <span className="text-gray-600 text-[11px]">=</span>
                    <input
                      aria-label={`attr-${i}-row-${ri}-value-${ci}`}
                      placeholder="value"
                      className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-[11px] text-white w-24"
                      value={c.value}
                      disabled={isReadOnly}
                      onChange={e => update(i, x => ({
                        ...x,
                        rows: x.rows.map((rw, rj) => rj === ri
                          ? rw.map((cc, cj) => cj === ci ? { ...cc, value: e.target.value } : cc) : rw),
                      }))}
                    />
                    {!isReadOnly && (
                      <button
                        aria-label={`remove-cell-${i}-${ri}-${ci}`}
                        className="text-[11px] text-gray-700 hover:text-red-400"
                        onClick={() => update(i, x => ({
                          ...x,
                          rows: x.rows.map((rw, rj) => rj === ri ? rw.filter((_, cj) => cj !== ci) : rw),
                        }))}
                      >
                        ✕
                      </button>
                    )}
                  </span>
                ))}
                {!isReadOnly && (
                  <button
                    aria-label={`add-cell-${i}-${ri}`}
                    className="text-[11px] text-gray-500 hover:text-gray-300"
                    onClick={() => update(i, x => ({
                      ...x,
                      rows: x.rows.map((rw, rj) => rj === ri ? [...rw, { tag: '', value: '' }] : rw),
                    }))}
                  >
                    + tag
                  </button>
                )}
              </div>
            ))}

            {!isReadOnly && (
              <button
                aria-label={`add-row-${i}`}
                className="text-[11px] text-gray-500 hover:text-gray-300 pl-2"
                onClick={() => update(i, x => ({ ...x, rows: [...x.rows, [{ tag: '', value: '' }]] }))}
              >
                + or-row
              </button>
            )}
          </div>
          )
        })}
      </div>

      {!isReadOnly && (
        <button
          className="px-2 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
          onClick={() => setAttrs(as => [...as, { name: '', enabled: true, required: false, rows: [[{ tag: '', value: '' }]] }])}
        >
          + Add attribute
        </button>
      )}
      {!valid && <div className="text-xs text-red-400">Every attribute needs a name.</div>}
    </SectionFrame>
  )
}
