import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'

const mockManifest = {
  run_id: 'run-xyz',
  name: 'Test run',
  city_slug: 'test-city',
  pipeline_version: '1.0.0',
  dataset_id: 'ds-123',
  config_params: {},
  stage_hashes: { parse: 'abc123', attributes: 'def456' },
  computed_in_this_run: ['parse'],
  status: 'completed',
  protected: false,
  tags: [],
  created_at: '2025-01-01T10:00:00Z',
  completed_at: '2025-01-01T11:00:00Z',
}

const mockDag = {
  nodes: [
    { id: 'parse', label: 'Parse', description: '', inputs: [], outputs: [], dependencies: [],
      status: { name: 'parse', status: 'completed', hash: null, wall_time: null, metrics: {}, error: null },
      version_count: 1, computed_hash: null, is_pinned: false },
  ],
  edges: [],
}

describe('RunDetail stage tab', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/cities/test-city/runs/run-xyz', () => HttpResponse.json(mockManifest)),
      http.get('/api/cities/test-city/dag', () => HttpResponse.json(mockDag)),
      http.get('/api/cities/test-city/runs/run-xyz/dependents', () => HttpResponse.json([])),
      http.get('/api/datasets/ds-123', () => HttpResponse.json({ dataset_id: 'ds-123', name: 'Test dataset', description: '', source_url: null, acquired_at: '2025-01-01T00:00:00Z', size_mb: 100, file_refs: [], source_available: true, protected: false, tags: [], run_count: 1 })),
    )
  })

  it('loads run manifest and shows run name', async () => {
    const { default: RunDetail } = await import('../pages/RunDetail')
    render(
      <MemoryRouter initialEntries={['/test-city/runs/run-xyz']}>
        <Routes>
          <Route path="/:slug/runs/:runId" element={<RunDetail />} />
        </Routes>
      </MemoryRouter>
    )
    // "Test run" appears in both breadcrumb and h1
    expect((await screen.findAllByText('Test run')).length).toBeGreaterThan(0)
  })

  it('shows stage state legend', async () => {
    const { default: RunDetail } = await import('../pages/RunDetail')
    render(
      <MemoryRouter initialEntries={['/test-city/runs/run-xyz']}>
        <Routes>
          <Route path="/:slug/runs/:runId" element={<RunDetail />} />
        </Routes>
      </MemoryRouter>
    )
    await screen.findAllByText('Test run')
    expect(screen.getByText('Computed')).toBeTruthy()
    expect(screen.getByText('Reused')).toBeTruthy()
    expect(screen.getByText('Missing')).toBeTruthy()
  })

  it('shows Stages, Map, Log tab buttons', async () => {
    const { default: RunDetail } = await import('../pages/RunDetail')
    render(
      <MemoryRouter initialEntries={['/test-city/runs/run-xyz']}>
        <Routes>
          <Route path="/:slug/runs/:runId" element={<RunDetail />} />
        </Routes>
      </MemoryRouter>
    )
    await screen.findAllByText('Test run')
    expect(screen.getByText('stages')).toBeTruthy()
    expect(screen.getByText('map')).toBeTruthy()
    expect(screen.getByText('log')).toBeTruthy()
  })
})
