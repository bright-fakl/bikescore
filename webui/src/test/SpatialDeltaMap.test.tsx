import { describe, it, expect, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import SpatialDeltaMap from '../components/SpatialDeltaMap'

vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children?: React.ReactNode }) => <div data-testid="map">{children}</div>,
  Source: ({ children }: { children?: React.ReactNode }) => <div data-testid="source">{children}</div>,
  Layer: () => <div data-testid="layer" />,
}))

const mockDelta = {
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: { road_id: 1, delta_class: 'improved', stress_a: 2, stress_b: 1 },
      geometry: { type: 'LineString', coordinates: [[0, 0], [1, 1]] },
    },
  ],
}

describe('SpatialDeltaMap', () => {
  it('shows a loading state while fetching', () => {
    server.use(
      http.get('/api/cities/test-city/runs/compare/spatial', () => new Promise(() => {})),
    )
    render(<SpatialDeltaMap citySlug="test-city" runIdA="run-a" runIdB="run-b" />)
    expect(screen.getByText(/Loading map/)).toBeInTheDocument()
  })

  it('renders the map and legend on success', async () => {
    server.use(
      http.get('/api/cities/test-city/runs/compare/spatial', () => HttpResponse.json(mockDelta)),
    )
    render(<SpatialDeltaMap citySlug="test-city" runIdA="run-a" runIdB="run-b" />)
    await waitFor(() => expect(screen.getByTestId('map')).toBeInTheDocument())
    expect(screen.getByText('Improved')).toBeInTheDocument()
    expect(screen.getByText('Worsened')).toBeInTheDocument()
    expect(screen.getByText('Unchanged')).toBeInTheDocument()
  })

  it('shows a not-found message on 404', async () => {
    server.use(
      http.get('/api/cities/test-city/runs/compare/spatial', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })),
    )
    render(<SpatialDeltaMap citySlug="test-city" runIdA="run-a" runIdB="run-b" />)
    await waitFor(() =>
      expect(screen.getByText(/No stress output available for one or both runs/)).toBeInTheDocument(),
    )
  })
})
