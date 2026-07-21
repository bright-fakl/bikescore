interface LayerConfig {
  id: string
  label: string
  group: string
  visible: boolean
  opacity: number
}

interface Props {
  layers: LayerConfig[]
  onToggle: (id: string) => void
  onOpacity: (id: string, value: number) => void
}

export default function LayerSwitcher({ layers, onToggle, onOpacity }: Props) {
  const groups = [...new Set(layers.map((l) => l.group))]

  return (
    <div className="bg-gray-900 border border-gray-700 rounded p-3 w-56 text-sm">
      {groups.map((grp) => (
        <div key={grp} className="mb-3">
          <div className="text-gray-400 text-xs font-bold uppercase mb-1">{grp}</div>
          {layers.filter((l) => l.group === grp).map((layer) => (
            <div key={layer.id} className="mb-1">
              <label className="flex items-center gap-2 text-gray-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={layer.visible}
                  onChange={() => onToggle(layer.id)}
                  className="accent-blue-500"
                />
                {layer.label}
              </label>
              {layer.visible && (
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={layer.opacity}
                  onChange={(e) => onOpacity(layer.id, parseFloat(e.target.value))}
                  className="w-full mt-0.5 accent-blue-500"
                />
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
