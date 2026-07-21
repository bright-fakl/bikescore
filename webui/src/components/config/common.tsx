import { useState } from 'react'
import { putScenarioConfig, putCityConfigStructured } from '../../api/client'
import type { ScenarioConfigPut } from '../../api/types'

/**
 * Where a config section saves to: a scenario file (scenario page) or a city's
 * scalar override layer (city page). The structured editors are target-agnostic.
 */
export type SaveTarget =
  | { kind: 'scenario'; name: string }
  | { kind: 'city'; slug: string }

/** Save state + a PUT helper scoped to one target, shared by every config editor. */
export function useSectionSave(target: SaveTarget, onSaved?: () => void) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  async function save(body: ScenarioConfigPut) {
    setSaving(true)
    setError(null)
    setMsg(null)
    try {
      if (target.kind === 'scenario') await putScenarioConfig(target.name, body)
      else await putCityConfigStructured(target.slug, body)
      setMsg('Saved')
      onSaved?.()
    } catch (e) {
      // Surface the server's 400 message (sum-to-100, unknown category, …) verbatim.
      setError(String((e as Error).message ?? e))
    } finally {
      setSaving(false)
    }
  }

  return { saving, error, msg, save, setError, setMsg }
}

interface FrameProps {
  title: string
  /** True when the scenario declares this domain (vs inheriting the default). */
  overridden?: boolean
  isReadOnly?: boolean
  saving?: boolean
  error?: string | null
  msg?: string | null
  /** Disable Save when the form fails its own client-side guard. */
  canSave?: boolean
  onSave?: () => void
  children: React.ReactNode
}

/** Consistent card chrome for a config section: title, inherited/overridden badge, Save. */
export function SectionFrame({
  title, overridden, isReadOnly, saving, error, msg, canSave = true, onSave, children,
}: FrameProps) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded p-4 space-y-3">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold text-gray-200">{title}</h3>
        <span className={`text-[10px] px-1.5 py-0.5 rounded ${
          overridden
            ? 'bg-indigo-900/40 text-indigo-300 border border-indigo-800'
            : 'bg-gray-800 text-gray-500'
        }`}>
          {overridden ? 'overridden' : 'inherited'}
        </span>
        {msg && <span className="text-xs text-green-400">{msg}</span>}
        {error && <span className="text-xs text-red-400">{error}</span>}
        {!isReadOnly && (
          <button
            onClick={onSave}
            disabled={saving || !canSave}
            className="ml-auto px-3 py-1 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
          >
            {saving ? 'Saving…' : 'Save'}
          </button>
        )}
      </div>
      {children}
    </div>
  )
}

/** Parse a free-form input string into the most specific JSON value (number/bool/string). */
export function coerceScalar(raw: string): string | number | boolean {
  const t = raw.trim()
  if (t === 'true') return true
  if (t === 'false') return false
  if (t !== '' && !Number.isNaN(Number(t))) return Number(t)
  return raw
}

/** Render a value for a text input. */
export function scalarToInput(v: unknown): string {
  if (v === null || v === undefined) return ''
  return String(v)
}
