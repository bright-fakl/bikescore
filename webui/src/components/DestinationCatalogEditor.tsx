import { useState } from 'react'
import type { CatalogDetail, CatalogTypeEditor, CatalogWriteBody } from '../api/types'
import { createDestinationCatalog, updateDestinationCatalog } from '../api/client'
import MatcherRowsEditor, {
  type Cell, cellsToRows, rowsToCells,
} from './MatcherRowsEditor'

const CLUSTERINGS = ['individual', 'poly', 'retail', 'transit']
const TYPE_KINDS = ['poi', 'network_path']

// Editable mirror of one type: numeric fields are strings while typed, matchers are cells.
interface EditType {
  name: string
  display_name: string
  score_id: string
  category: string
  weight: string
  clustering: string
  clustering_tolerance_m: string
  type: string
  enabled: boolean
  scoring: [string, string, string]
  nodes: Cell[][]
  areas: Cell[][]
  exclude: Cell[][]
  ways: Cell[][]
  human_explanation: string
  score_noun: string
  score_noun_singular: string
  score_noun_access: string
  advanced: boolean
}

function blankType(): EditType {
  return {
    name: '', display_name: '', score_id: '', category: 'core_services', weight: '',
    clustering: 'poly', clustering_tolerance_m: '50', type: 'poi', enabled: true,
    scoring: ['0.7', '0', '0'],
    nodes: [[{ tag: '', value: '' }]], areas: [], exclude: [], ways: [],
    human_explanation: '', score_noun: '', score_noun_singular: '', score_noun_access: '',
    advanced: false,
  }
}

function toEdit(t: CatalogTypeEditor): EditType {
  const sc = t.scoring ?? []
  return {
    name: t.name, display_name: t.display_name, score_id: t.score_id, category: t.category,
    weight: t.weight == null ? '' : String(t.weight),
    clustering: t.clustering, clustering_tolerance_m: String(t.clustering_tolerance_m),
    type: t.type, enabled: t.enabled,
    scoring: [String(sc[0] ?? 0), String(sc[1] ?? 0), String(sc[2] ?? 0)],
    nodes: rowsToCells(t.match.nodes), areas: rowsToCells(t.match.areas),
    exclude: rowsToCells(t.match.exclude), ways: rowsToCells(t.match.ways),
    human_explanation: t.human_explanation, score_noun: t.score_noun,
    score_noun_singular: t.score_noun_singular, score_noun_access: t.score_noun_access,
    advanced: false,
  }
}

function fromEdit(e: EditType): CatalogTypeEditor {
  const num = (s: string) => (s.trim() === '' ? 0 : Number(s))
  return {
    name: e.name.trim(), display_name: e.display_name.trim(), score_id: e.score_id.trim(),
    category: e.category.trim(),
    weight: e.weight.trim() === '' ? null : Number(e.weight),
    clustering: e.clustering, clustering_tolerance_m: num(e.clustering_tolerance_m),
    type: e.type, enabled: e.enabled,
    scoring: e.scoring.map(num),
    match: {
      nodes: cellsToRows(e.nodes), areas: cellsToRows(e.areas),
      exclude: cellsToRows(e.exclude), ways: cellsToRows(e.ways),
    },
    human_explanation: e.human_explanation.trim(), score_noun: e.score_noun.trim(),
    score_noun_singular: e.score_noun_singular.trim(),
    score_noun_access: e.score_noun_access.trim(),
  }
}

interface Props {
  /**
   * ``edit`` replaces the catalog named ``initial.name`` (name locked, PUT).
   * ``create`` writes a new project-level catalog (name editable, POST); when
   * ``initial`` is supplied it seeds the form (copy-from-existing — the caller
   * pre-fills ``initial.name`` with a unique suggestion).
   */
  mode: 'create' | 'edit'
  initial: CatalogDetail | null
  onClose: () => void
  onSaved: () => void
}

const inputCls = 'bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white'

export default function DestinationCatalogEditor({ mode, initial, onClose, onSaved }: Props) {
  const isNew = mode === 'create'
  const [name, setName] = useState(initial?.name ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [types, setTypes] = useState<EditType[]>(
    initial ? initial.types.map(toEdit) : [blankType()],
  )
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function updateType(i: number, fn: (t: EditType) => EditType) {
    setTypes(ts => ts.map((t, j) => (j === i ? fn(t) : t)))
  }

  const nameValid = !isNew || /^[\w-]+$/.test(name.trim())
  const typesValid = types.length > 0 && types.every(t => t.name.trim() !== '' && t.category.trim() !== '')

  async function save() {
    setSaving(true)
    setError(null)
    try {
      const built = types.map(fromEdit)
      if (isNew) {
        const body: CatalogWriteBody = { name: name.trim(), description, types: built }
        await createDestinationCatalog(body)
      } else {
        await updateDestinationCatalog(name, { description, types: built })
      }
      onSaved()
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-start justify-center z-50 overflow-y-auto py-8">
      <div className="bg-gray-950 border border-gray-800 rounded-lg w-full max-w-3xl mx-4 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <h2 className="text-base font-semibold text-gray-100">
            {isNew ? 'New destination catalog' : `Edit catalog: ${name}`}
          </h2>
          <button onClick={onClose} className="ml-auto text-gray-500 hover:text-gray-200 text-sm">✕</button>
        </div>

        {error && (
          <div className="p-2 bg-red-900/40 border border-red-700 rounded text-red-200 text-xs">
            {error}
          </div>
        )}

        <div className="flex gap-3">
          <label className="flex flex-col gap-1 text-[11px] text-gray-400">
            Name
            <input
              aria-label="catalog-name"
              className={`${inputCls} font-mono w-48`}
              value={name}
              disabled={!isNew}
              placeholder="my-catalog"
              onChange={e => setName(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-gray-400 flex-1">
            Description
            <input
              aria-label="catalog-description"
              className={inputCls}
              value={description}
              onChange={e => setDescription(e.target.value)}
            />
          </label>
        </div>
        {isNew && !nameValid && name.trim() !== '' && (
          <div className="text-xs text-red-400">Name may only contain letters, digits, - and _.</div>
        )}

        <div className="space-y-3">
          {types.map((t, i) => (
            <div key={i} className="border border-gray-800 rounded p-3 space-y-2.5 bg-gray-900/50">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  aria-label={`type-name-${i}`}
                  className={`${inputCls} font-mono w-36`}
                  placeholder="name"
                  value={t.name}
                  onChange={e => updateType(i, x => ({ ...x, name: e.target.value }))}
                />
                <input
                  aria-label={`type-display-${i}`}
                  className={`${inputCls} w-44`}
                  placeholder="display name"
                  value={t.display_name}
                  onChange={e => updateType(i, x => ({ ...x, display_name: e.target.value }))}
                />
                <label className="flex items-center gap-1 text-[11px] text-gray-400">
                  <input
                    type="checkbox"
                    aria-label={`type-enabled-${i}`}
                    checked={t.enabled}
                    onChange={e => updateType(i, x => ({ ...x, enabled: e.target.checked }))}
                  />
                  enabled
                </label>
                <button
                  aria-label={`remove-type-${i}`}
                  className="ml-auto text-xs text-gray-600 hover:text-red-400"
                  onClick={() => setTypes(ts => ts.filter((_, j) => j !== i))}
                >
                  Delete type
                </button>
              </div>

              <div className="flex flex-wrap gap-2">
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  category
                  <input
                    aria-label={`type-category-${i}`}
                    className={`${inputCls} w-32`}
                    value={t.category}
                    onChange={e => updateType(i, x => ({ ...x, category: e.target.value }))}
                  />
                </label>
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  weight
                  <input
                    aria-label={`type-weight-${i}`}
                    className={`${inputCls} w-20`}
                    placeholder="auto"
                    value={t.weight}
                    onChange={e => updateType(i, x => ({ ...x, weight: e.target.value }))}
                  />
                </label>
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  clustering
                  <select
                    aria-label={`type-clustering-${i}`}
                    className={inputCls}
                    value={t.clustering}
                    onChange={e => updateType(i, x => ({ ...x, clustering: e.target.value }))}
                  >
                    {CLUSTERINGS.map(c => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  tolerance (m)
                  <input
                    aria-label={`type-tolerance-${i}`}
                    className={`${inputCls} w-20`}
                    value={t.clustering_tolerance_m}
                    onChange={e => updateType(i, x => ({ ...x, clustering_tolerance_m: e.target.value }))}
                  />
                </label>
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  kind
                  <select
                    aria-label={`type-kind-${i}`}
                    className={inputCls}
                    value={t.type}
                    onChange={e => updateType(i, x => ({ ...x, type: e.target.value }))}
                  >
                    {TYPE_KINDS.map(k => <option key={k} value={k}>{k}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                  scoring (1st, 2nd, 3rd)
                  <span className="flex gap-1">
                    {[0, 1, 2].map(si => (
                      <input
                        key={si}
                        aria-label={`type-scoring-${i}-${si}`}
                        className={`${inputCls} w-14`}
                        value={t.scoring[si]}
                        onChange={e => updateType(i, x => {
                          const s = [...x.scoring] as [string, string, string]
                          s[si] = e.target.value
                          return { ...x, scoring: s }
                        })}
                      />
                    ))}
                  </span>
                </label>
              </div>

              <MatcherRowsEditor
                label="Node match"
                idPrefix={`type-${i}-nodes`}
                rows={t.nodes}
                onChange={rows => updateType(i, x => ({ ...x, nodes: rows }))}
              />
              <MatcherRowsEditor
                label="Area match"
                idPrefix={`type-${i}-areas`}
                rows={t.areas}
                onChange={rows => updateType(i, x => ({ ...x, areas: rows }))}
              />

              <button
                className="text-[11px] text-gray-500 hover:text-gray-300"
                onClick={() => updateType(i, x => ({ ...x, advanced: !x.advanced }))}
              >
                {t.advanced ? '▾ Advanced' : '▸ Advanced'}
              </button>
              {t.advanced && (
                <div className="space-y-2.5 border-l border-gray-800 pl-3">
                  <MatcherRowsEditor
                    label="Exclude match"
                    idPrefix={`type-${i}-exclude`}
                    rows={t.exclude}
                    onChange={rows => updateType(i, x => ({ ...x, exclude: rows }))}
                  />
                  {t.type === 'network_path' && (
                    <MatcherRowsEditor
                      label="Way match"
                      idPrefix={`type-${i}-ways`}
                      rows={t.ways}
                      onChange={rows => updateType(i, x => ({ ...x, ways: rows }))}
                    />
                  )}
                  <div className="flex flex-wrap gap-2">
                    {([
                      ['score_id', 'score id'],
                      ['human_explanation', 'human explanation'],
                      ['score_noun', 'score noun'],
                      ['score_noun_singular', 'noun (singular)'],
                      ['score_noun_access', 'noun (access)'],
                    ] as const).map(([key, lbl]) => (
                      <label key={key} className="flex flex-col gap-0.5 text-[10px] text-gray-500">
                        {lbl}
                        <input
                          aria-label={`type-${key}-${i}`}
                          className={`${inputCls} w-40`}
                          value={t[key]}
                          onChange={e => updateType(i, x => ({ ...x, [key]: e.target.value }))}
                        />
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>

        <button
          className="px-2 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
          onClick={() => setTypes(ts => [...ts, blankType()])}
        >
          + Add type
        </button>

        <div className="flex items-center gap-2 pt-2 border-t border-gray-800">
          {!typesValid && (
            <span className="text-xs text-red-400">Every type needs a name and a category.</span>
          )}
          <button
            onClick={onClose}
            className="ml-auto px-3 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
          >
            Cancel
          </button>
          <button
            onClick={save}
            disabled={saving || !typesValid || !nameValid || name.trim() === ''}
            className="px-3 py-1 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
          >
            {saving ? 'Saving…' : 'Save catalog'}
          </button>
        </div>
      </div>
    </div>
  )
}
