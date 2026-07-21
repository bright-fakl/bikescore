import { useState } from 'react'
import type { LogLine } from '../stores/runStore'

export type { LogLine }

const LEVEL_COLOUR: Record<string, string> = {
  DEBUG:    'text-gray-500',
  INFO:     'text-gray-300',
  WARNING:  'text-yellow-400',
  ERROR:    'text-red-400',
  CRITICAL: 'text-red-600',
}

interface Props {
  logs: LogLine[]
}

export default function LogViewer({ logs }: Props) {
  const [levelFilter, setLevelFilter] = useState<string>('ALL')
  const [stageFilter, setStageFilter] = useState<string>('ALL')
  const [search, setSearch] = useState('')

  const levels = ['ALL', 'DEBUG', 'INFO', 'WARNING', 'ERROR']
  const stages = ['ALL', ...Array.from(new Set(logs.map(l => l.stage).filter(Boolean))) as string[]]

  const visible = logs.filter(l => {
    if (levelFilter !== 'ALL' && l.level !== levelFilter) return false
    if (stageFilter !== 'ALL' && l.stage !== stageFilter) return false
    if (search && !l.message.toLowerCase().includes(search.toLowerCase())) return false
    return true
  })

  return (
    <div className="flex flex-col h-full">
      <div className="flex gap-2 mb-2 flex-wrap items-center">
        {/* Level filter */}
        <div className="flex gap-1">
          {levels.map(lvl => (
            <button
              key={lvl}
              onClick={() => setLevelFilter(lvl)}
              className={`px-2 py-0.5 text-xs rounded ${levelFilter === lvl ? 'bg-blue-600' : 'bg-gray-700 hover:bg-gray-600'}`}
            >
              {lvl}
            </button>
          ))}
        </div>

        {/* Stage filter */}
        {stages.length > 1 && (
          <select
            className="bg-gray-800 border border-gray-700 rounded px-2 py-0.5 text-xs text-gray-200"
            value={stageFilter}
            onChange={e => setStageFilter(e.target.value)}
          >
            {stages.map(s => (
              <option key={s} value={s}>{s === 'ALL' ? 'All stages' : s}</option>
            ))}
          </select>
        )}

        <input
          className="ml-auto bg-gray-800 border border-gray-600 rounded px-2 py-0.5 text-xs text-gray-200 w-40"
          placeholder="Search…"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      <div className="flex-1 overflow-y-auto font-mono text-xs bg-gray-950 rounded p-2 space-y-0.5">
        {visible.length === 0 && (
          <div className="text-gray-600">No log lines</div>
        )}
        {visible.map((l, i) => (
          <div key={i} className={LEVEL_COLOUR[l.level] ?? 'text-gray-300'}>
            <span className="text-gray-600 mr-2">
              {new Date(l.ts).toISOString().slice(11, 23)}
            </span>
            <span className="text-gray-500 mr-2">[{l.level}]</span>
            {l.stage && <span className="text-blue-500 mr-2">[{l.stage}]</span>}
            {l.message}
          </div>
        ))}
      </div>
    </div>
  )
}
