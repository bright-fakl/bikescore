import { create } from 'zustand'

export interface LogLine {
  level: string
  message: string
  ts: number
  stage?: string
}

interface RunStore {
  logs: LogLine[]
  appendLog: (level: string, message: string, stage?: string) => void
  clearRun: () => void
}

export const useRunStore = create<RunStore>((set) => ({
  logs: [],
  appendLog: (level, message, stage) =>
    set(s => ({
      logs: [...s.logs.slice(-999), { level, message, ts: Date.now(), stage }],
    })),
  clearRun: () => set({ logs: [] }),
}))
