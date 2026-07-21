import type { MatchRow } from '../api/types'

/** One AND-cell of a matcher row: a tag plus its (string-encoded) value. */
export interface Cell { tag: string; value: string }

/** Matcher values are tag strings or numbers (not booleans), like 34h/34m. */
function tagScalar(raw: string): string | number {
  const t = raw.trim()
  if (t !== '' && !Number.isNaN(Number(t))) return Number(t)
  return raw
}

/** value encoding: null → '' (present), '!' (absent), list → 'a,b', scalar → as-is. */
export function encodeVal(v: MatchRow[string]): string {
  if (v === null || v === undefined) return ''
  if (Array.isArray(v)) return v.join(',')
  return String(v)
}
export function decodeVal(s: string): MatchRow[string] {
  const t = s.trim()
  if (t === '') return null
  if (t === '!') return '!'
  if (t.includes(',')) return t.split(',').map(x => tagScalar(x.trim()))
  return tagScalar(t)
}

export function rowsToCells(rows: MatchRow[]): Cell[][] {
  return (rows ?? []).map(row =>
    Object.entries(row).map(([tag, val]) => ({ tag, value: encodeVal(val) })),
  )
}
export function cellsToRows(cells: Cell[][]): MatchRow[] {
  return cells.map(cs => {
    const row: MatchRow = {}
    for (const c of cs) {
      const tag = c.tag.trim()
      if (tag) row[tag] = decodeVal(c.value)
    }
    return row
  })
}

interface Props {
  label: string
  rows: Cell[][]
  disabled?: boolean
  idPrefix: string
  onChange: (rows: Cell[][]) => void
}

/**
 * Editor for one OSM matcher: rows are OR'd, tag=value cells within a row are AND'd.
 * A blank value means the tag is present; `!` means absent; commas make a list.
 * Mirrors the intersection-attributes matcher UI (34h) so authoring is consistent.
 */
export default function MatcherRowsEditor({ label, rows, disabled, idPrefix, onChange }: Props) {
  function setRow(ri: number, fn: (r: Cell[]) => Cell[]) {
    onChange(rows.map((r, j) => (j === ri ? fn(r) : r)))
  }

  return (
    <div className="space-y-1.5">
      <div className="text-[11px] font-semibold text-gray-400 uppercase">{label}</div>
      {rows.length === 0 && (
        <div className="text-[11px] text-gray-600 italic pl-2">no rows (never matches)</div>
      )}
      {rows.map((cells, ri) => (
        <div key={ri} className="flex flex-wrap items-center gap-1.5 pl-2">
          {ri > 0 && <span className="text-[10px] text-gray-600 uppercase">or</span>}
          {cells.map((c, ci) => (
            <span key={ci} className="flex items-center gap-1">
              <input
                aria-label={`${idPrefix}-row-${ri}-tag-${ci}`}
                placeholder="tag"
                className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-[11px] text-white font-mono w-28"
                value={c.tag}
                disabled={disabled}
                onChange={e => setRow(ri, r =>
                  r.map((cc, cj) => (cj === ci ? { ...cc, tag: e.target.value } : cc)))}
              />
              <span className="text-gray-600 text-[11px]">=</span>
              <input
                aria-label={`${idPrefix}-row-${ri}-value-${ci}`}
                placeholder="value"
                className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-[11px] text-white w-24"
                value={c.value}
                disabled={disabled}
                onChange={e => setRow(ri, r =>
                  r.map((cc, cj) => (cj === ci ? { ...cc, value: e.target.value } : cc)))}
              />
              {!disabled && (
                <button
                  aria-label={`${idPrefix}-remove-cell-${ri}-${ci}`}
                  className="text-[11px] text-gray-700 hover:text-red-400"
                  onClick={() => setRow(ri, r => r.filter((_, cj) => cj !== ci))}
                >
                  ✕
                </button>
              )}
            </span>
          ))}
          {!disabled && (
            <>
              <button
                aria-label={`${idPrefix}-add-cell-${ri}`}
                className="text-[11px] text-gray-500 hover:text-gray-300"
                onClick={() => setRow(ri, r => [...r, { tag: '', value: '' }])}
              >
                + tag
              </button>
              <button
                aria-label={`${idPrefix}-remove-row-${ri}`}
                className="text-[11px] text-gray-700 hover:text-red-400 ml-1"
                onClick={() => onChange(rows.filter((_, j) => j !== ri))}
              >
                remove row
              </button>
            </>
          )}
        </div>
      ))}
      {!disabled && (
        <button
          aria-label={`${idPrefix}-add-row`}
          className="text-[11px] text-gray-500 hover:text-gray-300 pl-2"
          onClick={() => onChange([...rows, [{ tag: '', value: '' }]])}
        >
          + or-row
        </button>
      )}
    </div>
  )
}
