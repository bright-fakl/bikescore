import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'

vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children?: React.ReactNode }) => <div data-testid="map">{children}</div>,
  Source: ({ children }: { children?: React.ReactNode }) => <div data-testid="source">{children}</div>,
  Layer: () => <div data-testid="layer" />,
}))

const mockComparison = {
  run_id_a: 'run-a',
  run_id_b: 'run-b',
  output_diff: [],
}

const mockManifest = (runId: string) => ({
  run_id: runId,
  name: `Run ${runId}`,
  city_slug: 'test-city',
  pipeline_version: '1.0.0',
  dataset_id: 'ds-123',
  config_params: {},
  stage_hashes: {},
  computed_in_this_run: [],
  status: 'completed',
  protected: false,
  tags: [],
  created_at: '2025-01-01T10:00:00Z',
  completed_at: '2025-01-01T11:00:00Z',
})

const mockSpatialDelta = {
  type: 'FeatureCollection',
  features: [],
}

describe('RunComparison map tab', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/cities/test-city/runs/compare', () => HttpResponse.json(mockComparison)),
      http.get('/api/cities/test-city/runs/run-a', () => HttpResponse.json(mockManifest('run-a'))),
      http.get('/api/cities/test-city/runs/run-b', () => HttpResponse.json(mockManifest('run-b'))),
      http.get('/api/cities/test-city/runs/compare/spatial', () => HttpResponse.json(mockSpatialDelta)),
    )
  })

  it('switches to the map tab and renders the spatial delta map', async () => {
    const { default: RunComparison } = await import('../pages/RunComparison')
    render(
      <MemoryRouter initialEntries={['/test-city/runs/compare?run_a=run-a&run_b=run-b']}>
        <Routes>
          <Route path="/:slug/runs/compare" element={<RunComparison />} />
        </Routes>
      </MemoryRouter>
    )

    await screen.findByText('Config Diff')
    fireEvent.click(screen.getByText('Map'))

    await waitFor(() => expect(screen.getByTestId('map')).toBeInTheDocument())
  })
})
