import { useEffect, useState } from 'react'
import { getCityAttributes } from '../api/client'
import type { EffectiveAttributeInfo } from '../api/types'

interface Props {
  slug: string
}

function TypeBadge({ type }: { type: 'built-in' | 'custom' }) {
  const cls = type === 'built-in'
    ? 'bg-gray-800 text-gray-400'
    : 'bg-blue-900/40 text-blue-300 border border-blue-800'
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{type}</span>
}

// The Attributes stage's effective attribute list. Since Phase 34i the per-stage
// "gate" concept is gone — every way attribute runs in this one stage — so the list
// is flat (no gate grouping/filtering).
export default function StageAttributesList({ slug }: Props) {
  const [attributes, setAttributes] = useState<EffectiveAttributeInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getCityAttributes(slug)
      .then(all => setAttributes(all))
      .catch(e => setError(String((e as Error).message ?? e)))
      .finally(() => setLoading(false))
  }, [slug])

  if (loading) return <div className="text-xs text-gray-600">Loading attributes…</div>
  if (error) return <div className="text-xs text-red-400">{error}</div>

  if (attributes.length === 0) {
    return <div className="text-xs text-gray-600">No attributes active for this stage.</div>
  }

  return (
    <div className="space-y-1">
      {attributes.map(feat => (
        <div
          key={feat.name}
          className="bg-gray-800/60 rounded px-2 py-1.5"
          title={
            feat.type === 'built-in'
              ? 'Built-in attributes are defined in the standard-bna.yaml catalog.'
              : undefined
          }
        >
          <div className="flex items-center gap-1.5 mb-0.5">
            <span className="text-xs font-mono text-gray-200">{feat.name}</span>
            <TypeBadge type={feat.type} />
          </div>
          {feat.extra_tags.length > 0 && (
            <div className="text-[10px] text-gray-600 truncate">
              tags: {feat.extra_tags.slice(0, 4).join(', ')}
              {feat.extra_tags.length > 4 && '…'}
            </div>
          )}
          {feat.description && (
            <div className="text-[10px] text-gray-500 truncate">{feat.description}</div>
          )}
        </div>
      ))}
    </div>
  )
}
