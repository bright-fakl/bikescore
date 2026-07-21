import { useState } from 'react'
import type { ScenarioConfigPut } from '../../api/types'
import type { SaveTarget } from './common'
import { SectionFrame, useSectionSave, coerceScalar, scalarToInput } from './common'

type Domain = 'globals' | 'connectivity' | 'city'

interface Props {
  target: SaveTarget
  title: string
  domain: Domain
  values: Record<string, unknown>
  overridden?: boolean
  isReadOnly?: boolean
  onSaved?: () => void
}

/**
 * Labeled field form for a flat config domain (globals / connectivity / city). The
 * input widget is chosen from each field's current value type (boolean → checkbox,
 * number/string → text), and values coerce back to the most specific JSON type on save.
 */
export default function ScalarFieldsEditor({
  target, title, domain, values, overridden, isReadOnly, onSaved,
}: Props) {
  const [fields, setFields] = useState<Record<string, unknown>>({ ...values })
  const { saving, error, msg, save } = useSectionSave(target, onSaved)

  function onSave() {
    const body: ScenarioConfigPut = { [domain]: fields }
    save(body)
  }

  return (
    <SectionFrame
      title={title}
      overridden={overridden}
      isReadOnly={isReadOnly}
      saving={saving}
      error={error}
      msg={msg}
      onSave={onSave}
    >
      <div className="space-y-1.5">
        {Object.keys(fields).sort().map(key => {
          const v = fields[key]
          const isBool = typeof v === 'boolean'
          return (
            <div key={key} className="flex items-center gap-2">
              <label className="text-xs text-gray-400 font-mono w-52 truncate" title={key}>{key}</label>
              {isBool ? (
                <input
                  type="checkbox"
                  aria-label={`${domain}-${key}`}
                  checked={Boolean(v)}
                  disabled={isReadOnly}
                  onChange={e => setFields(f => ({ ...f, [key]: e.target.checked }))}
                />
              ) : (
                <input
                  aria-label={`${domain}-${key}`}
                  className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-40"
                  value={scalarToInput(v)}
                  disabled={isReadOnly}
                  onChange={e => setFields(f => ({ ...f, [key]: coerceScalar(e.target.value) }))}
                />
              )}
            </div>
          )
        })}
        {Object.keys(fields).length === 0 && (
          <div className="text-xs text-gray-600 italic">No fields.</div>
        )}
      </div>
    </SectionFrame>
  )
}
