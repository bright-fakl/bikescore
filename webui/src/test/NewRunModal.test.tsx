import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import NewRunModal from '../components/NewRunModal'

const mockRuns = [
  { run_id: 'run-aaa', run_name: 'Baseline', started_at: '2025-01-01T00:00:00Z', updated_at: '2025-01-01T01:00:00Z', status: 'completed', progress: 1.0, intent: null, has_log: false },
]
const mockStages = [
  { name: 'parse', description: 'Parse OSM' },
  { name: 'attributes', description: 'Attributes' },
]
const mockScenarios = [
  { name: 'default', source: 'builtin', description: 'default', default: true },
  { name: 'low-stress', source: 'user', description: 'lower thresholds', default: false },
]
const mockPlan = {
  stages: [
    { stage_name: 'parse', action: 'compute', reason: 'no cache', reuse_hash: null },
    { stage_name: 'attributes', action: 'reuse', reason: 'cache hit', reuse_hash: 'abc123' },
  ],
}
const mockEffective = {
  params: {},
  provenance: { 'imputation.city_default_speed': 'scenario:low-stress' },
}

describe('NewRunModal (run launcher)', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/cities/test-city/runs', () => HttpResponse.json(mockRuns)),
      http.get('/api/stages', () => HttpResponse.json(mockStages)),
      http.get('/api/scenarios', () => HttpResponse.json(mockScenarios)),
      http.get('/api/cities/test-city/datasets', () => HttpResponse.json([])),
      http.post('/api/cities/test-city/run/plan', () => HttpResponse.json(mockPlan)),
      http.post('/api/cities/test-city/config/effective', () => HttpResponse.json(mockEffective)),
      http.post('/api/cities/test-city/run', () => HttpResponse.json({ run_id: 'run-new' })),
    )
  })

  it('shows base run step initially', async () => {
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={vi.fn()} /></MemoryRouter>)
    expect(screen.getByText(/1. Start from/)).toBeTruthy()
    expect(await screen.findByText('Start fresh (default config)')).toBeTruthy()
  })

  it('shows existing completed runs in base step', async () => {
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={vi.fn()} /></MemoryRouter>)
    expect(await screen.findByText('Baseline')).toBeTruthy()
  })

  it('advances to config step and lists scenarios', async () => {
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={vi.fn()} /></MemoryRouter>)
    await screen.findByText('Start fresh (default config)')
    fireEvent.click(screen.getByText('Next →'))
    expect(await screen.findByText(/Run with scenario/)).toBeTruthy()
    expect(screen.getByText('low-stress')).toBeTruthy()
  })

  it('loads preview (effective config + plan) on Preview click', async () => {
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={vi.fn()} /></MemoryRouter>)
    await screen.findByText('Start fresh (default config)')
    fireEvent.click(screen.getByText('Next →'))
    await screen.findByText(/Run with scenario/)
    fireEvent.click(screen.getByText('Preview →'))
    expect(await screen.findByText('parse')).toBeTruthy()
    expect(screen.getByText('compute')).toBeTruthy()
    expect(screen.getByText('reuse')).toBeTruthy()
    // effective-config provenance is shown
    expect(screen.getByText('scenario:low-stress')).toBeTruthy()
  })

  it('enables Start Run once a name is set on the name step', async () => {
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={vi.fn()} /></MemoryRouter>)
    await screen.findByText('Start fresh (default config)')
    fireEvent.click(screen.getByText('Next →'))
    await screen.findByText(/Run with scenario/)
    fireEvent.click(screen.getByText('Preview →'))
    await screen.findByText('parse')
    fireEvent.click(screen.getByText('Next →'))
    const nameInput = await screen.findByPlaceholderText(/scenic-amber-falcon/)
    fireEvent.change(nameInput, { target: { value: 'My run' } })
    const startBtn = screen.getByText('Start Run').closest('button')!
    expect(startBtn.disabled).toBe(false)
  })

  it('calls onStarted after successful run start', async () => {
    const onStarted = vi.fn()
    render(<MemoryRouter><NewRunModal slug="test-city" onClose={vi.fn()} onStarted={onStarted} /></MemoryRouter>)
    await screen.findByText('Start fresh (default config)')
    fireEvent.click(screen.getByText('Next →'))
    await screen.findByText(/Run with scenario/)
    fireEvent.click(screen.getByText('Preview →'))
    await screen.findByText('parse')
    fireEvent.click(screen.getByText('Next →'))
    const nameInput = await screen.findByPlaceholderText(/scenic-amber-falcon/)
    fireEvent.change(nameInput, { target: { value: 'Test run' } })
    await screen.findByText('Start Run')
    fireEvent.click(screen.getByText('Start Run'))
    await waitFor(() => expect(onStarted).toHaveBeenCalledWith('run-new'))
  })
})
