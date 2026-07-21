import { Handle, Position } from 'reactflow'
import type { NodeProps } from 'reactflow'
import type { StageStatusInfo } from '../api/types'

// Maps run-manifest derived states to the status field we use
const STATUS_BG: Record<string, string> = {
  not_started: 'bg-gray-700 border-gray-600',
  running:     'bg-blue-700 border-blue-400 animate-pulse',
  completed:   'bg-green-700 border-green-500',        // "computed" in run context
  cache_hit:   'bg-amber-700/60 border-amber-500/60',  // "reused" in run context
  failed:      'bg-red-700 border-red-500',
  aborted:     'bg-orange-600 border-orange-400',
  // Extra states used via RunDetail overlay
  missing:     'bg-gray-800 border-red-600',
  skipped:     'bg-gray-900 border-gray-700',
}

const STATUS_ICON: Record<string, string> = {
  not_started: '',
  running:     '⟳',
  completed:   '✓',
  cache_hit:   '⚡',
  failed:      '✗',
  aborted:     '⊘',
  missing:     '?',
  skipped:     '—',
}

export interface StageNodeData {
  label: string
  info: StageStatusInfo
  version_count: number
  computed_hash: string | null
  is_pinned: boolean
  config_mismatch?: boolean
  onClick: () => void
  onVersionsClick?: () => void
}

const HANDLE_STYLE = { opacity: 0 }

export default function StageNode({ data }: NodeProps<StageNodeData>) {
  const bg = STATUS_BG[data.info.status] ?? STATUS_BG.not_started
  const icon = STATUS_ICON[data.info.status] ?? ''
  return (
    <>
      <Handle id="t" type="target"  position={Position.Top}    style={HANDLE_STYLE} />
      <Handle id="l" type="target"  position={Position.Left}   style={HANDLE_STYLE} />
      <div
        className={`px-3 py-2 rounded border text-white text-xs min-w-[110px] cursor-pointer ${bg}`}
        onClick={data.onClick}
      >
        <div className="font-semibold flex items-center gap-1">
          {icon && <span>{icon}</span>}
          {data.label}
        </div>
        {data.info.wall_time != null && (
          <div className="text-gray-300 text-[10px]">{data.info.wall_time.toFixed(1)}s</div>
        )}
        {data.version_count > 1 && (
          <span
            className="text-[9px] bg-amber-700 text-amber-100 rounded px-1 cursor-pointer mt-0.5 inline-block"
            onClick={(e) => { e.stopPropagation(); data.onVersionsClick?.() }}
          >
            {data.version_count} ver
          </span>
        )}
      </div>
      <Handle id="b" type="source"  position={Position.Bottom} style={HANDLE_STYLE} />
      <Handle id="r" type="source"  position={Position.Right}  style={HANDLE_STYLE} />
    </>
  )
}
