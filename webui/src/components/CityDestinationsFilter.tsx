import { useEffect, useState } from 'react'
import { getCityDestinationFilter, setCityDestinationFilter } from '../api/client'

const STANDARD_TYPES = [
  'schools', 'colleges', 'universities',
  'doctors', 'dentists', 'hospitals', 'pharmacies',
  'supermarkets', 'social_services',
  'parks', 'community_centers',
  'retail', 'transit',
]

interface Props {
  slug: string
}

export default function CityDestinationsFilter({ slug }: Props) {
  const [checked, setChecked] = useState<Set<string>>(new Set(STANDARD_TYPES))
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getCityDestinationFilter(slug)
      .then(resp => {
        if (resp.filter_mode === 'none') {
          setChecked(new Set(STANDARD_TYPES))
        } else if (resp.filter_mode === 'include') {
          setChecked(new Set(resp.types))
        } else {
          // exclude mode: checked = all except excluded
          const excluded = new Set(resp.types)
          setChecked(new Set(STANDARD_TYPES.filter(t => !excluded.has(t))))
        }
      })
      .catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }, [slug])

  async function toggle(name: string) {
    const next = new Set(checked)
    if (next.has(name)) next.delete(name)
    else next.add(name)
    setChecked(next)

    setSaving(true)
    setError(null)
    try {
      const unchecked = STANDARD_TYPES.filter(t => !next.has(t))
      if (unchecked.length === 0) {
        await setCityDestinationFilter(slug, { filter_mode: 'none', types: [] })
      } else {
        await setCityDestinationFilter(slug, { filter_mode: 'exclude', types: unchecked })
      }
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="text-xs text-gray-500">Loading destinations…</div>

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-gray-400">Destination types</span>
        {saving && <span className="text-xs text-gray-600">Saving…</span>}
      </div>
      {error && <div className="text-xs text-red-400">{error}</div>}
      <div className="space-y-1">
        {STANDARD_TYPES.map(name => (
          <label key={name} className="flex items-center gap-2 cursor-pointer group">
            <input
              type="checkbox"
              checked={checked.has(name)}
              onChange={() => toggle(name)}
              disabled={saving}
              aria-label={`dest-${name}`}
            />
            <span className={`text-xs font-mono ${checked.has(name) ? 'text-gray-200' : 'text-gray-600'}`}>
              {name}
            </span>
          </label>
        ))}
      </div>
      <div className="text-xs text-gray-600 italic">
        Unchecked types are excluded from all runs in this city.
      </div>
    </div>
  )
}
