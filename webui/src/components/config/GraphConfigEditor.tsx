import { useState } from 'react'
import type { SaveTarget } from './common'
import { SectionFrame, useSectionSave } from './common'

const LINK_STRESS_MODELS = ['max', 'segment_only', 'sum'] as const

interface Props {
  target: SaveTarget
  graph: { low_stress_threshold: number; extra_thresholds: number[]; link_stress_model: string }
  overridden?: boolean
  isReadOnly?: boolean
  onSaved?: () => void
}

/** graph.low_stress_threshold + extra_thresholds list + link_stress_model dropdown (34g). */
export default function GraphConfigEditor({
  target, graph, overridden, isReadOnly, onSaved,
}: Props) {
  const [lowStress, setLowStress] = useState(graph.low_stress_threshold)
  const [thresholds, setThresholds] = useState<number[]>([...(graph.extra_thresholds ?? [])])
  const [model, setModel] = useState(graph.link_stress_model)
  const { saving, error, msg, save } = useSectionSave(target, onSaved)

  return (
    <SectionFrame
      title="Graph"
      overridden={overridden}
      isReadOnly={isReadOnly}
      saving={saving}
      error={error}
      msg={msg}
      onSave={() => save({ graph: {
        low_stress_threshold: lowStress,
        extra_thresholds: thresholds,
        link_stress_model: model,
      } })}
    >
      <div className="flex items-center gap-2">
        <label className="text-xs text-gray-400 w-40">low_stress_threshold</label>
        <input
          type="number"
          aria-label="low_stress_threshold"
          className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-24"
          value={lowStress}
          disabled={isReadOnly}
          onChange={e => setLowStress(Number(e.target.value) || 0)}
        />
      </div>

      <div className="flex items-center gap-2">
        <label className="text-xs text-gray-400 w-40">link_stress_model</label>
        <select
          aria-label="link_stress_model"
          className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white"
          value={model}
          disabled={isReadOnly}
          onChange={e => setModel(e.target.value)}
        >
          {LINK_STRESS_MODELS.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
      </div>

      <div>
        <div className="text-xs text-gray-400 mb-1">extra_thresholds</div>
        <div className="space-y-1">
          {thresholds.map((t, i) => (
            <div key={i} className="flex items-center gap-2">
              <input
                type="number"
                aria-label={`extra-threshold-${i}`}
                className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-24"
                value={t}
                disabled={isReadOnly}
                onChange={e => setThresholds(ts => ts.map((v, j) => j === i ? (Number(e.target.value) || 0) : v))}
              />
              {!isReadOnly && (
                <button
                  aria-label={`remove-threshold-${i}`}
                  className="text-xs text-gray-600 hover:text-red-400"
                  onClick={() => setThresholds(ts => ts.filter((_, j) => j !== i))}
                >
                  ✕
                </button>
              )}
            </div>
          ))}
          {!isReadOnly && (
            <button
              className="px-2 py-1 text-xs border border-gray-700 rounded text-gray-300 hover:text-white"
              onClick={() => setThresholds(ts => [...ts, 0])}
            >
              + Add threshold
            </button>
          )}
        </div>
      </div>
    </SectionFrame>
  )
}
