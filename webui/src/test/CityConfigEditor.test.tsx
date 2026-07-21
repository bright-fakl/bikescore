import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import CityConfigEditor from '../pages/CityConfigEditor'

const mockConfig = {
  base: 'default',
  dataset: 'ds-1',
  overrides: { city: { default_speed: 22 } },
}
const mockStructured = {
  declared: { city: { default_speed: 22 } },
  effective: {
    scoring: { people: 15, category_weights: { opportunity: 20 } },
    graph: { low_stress_threshold: 1, extra_thresholds: [], link_stress_model: 'max' },
    connectivity: {},
    globals: {},
    city: { default_speed: 22, state_default_speed: 55, country: 'US' },
    variables: { max_low_stress_speed: 25 },
    intersection_attributes: [],
  },
}
const mockScenarios = [
  { name: 'default', source: 'builtin', description: '', default: true },
  { name: 'low-stress', source: 'user', description: '', default: false },
]
const mockDatasets = [
  { dataset_id: 'ds-1', name: 'DC 2025', description: '', source_url: null, acquired_at: '2025-01-01T00:00:00Z', size_mb: 1, file_refs: [], source_available: true, protected: false, tags: [], run_count: 0 },
]

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/test-city/config']}>
      <Routes><Route path="/:slug/config" element={<CityConfigEditor />} /></Routes>
    </MemoryRouter>
  )
}

describe('CityConfigEditor', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/cities/test-city/city-config', () => HttpResponse.json(mockConfig)),
      http.get('/api/cities/test-city/city-config/config', () => HttpResponse.json(mockStructured)),
      http.get('/api/cities/test-city/city-config/destinations', () => HttpResponse.json({ filter_mode: 'none', types: [] })),
      http.get('/api/cities/test-city/datasets', () => HttpResponse.json(mockDatasets)),
      http.get('/api/scenarios', () => HttpResponse.json(mockScenarios)),
    )
  })

  it('renders the single-scenario selector', async () => {
    renderPage()
    expect(await screen.findByText('City Configuration')).toBeTruthy()
    const sel = screen.getByLabelText('scenario') as HTMLSelectElement
    expect(sel.value).toBe('default')
  })

  it('renders no rule builder (rules belong to scenarios)', async () => {
    renderPage()
    await screen.findByText('City Configuration')
    // Rules authoring lives on the scenario page; the city page only links there.
    expect(screen.queryByText(/RuleBuilder/i)).toBeNull()
    expect(screen.queryByLabelText('ruleset-select')).toBeNull()
    expect(screen.getByText('scenario page')).toBeTruthy()
  })

  it('changes the city scenario', async () => {
    let putBody: unknown = null
    server.use(http.put('/api/cities/test-city/city-config/scenario', async ({ request }) => {
      putBody = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('City Configuration')
    const sel = screen.getByLabelText('scenario') as HTMLSelectElement
    fireEvent.change(sel, { target: { value: 'low-stress' } })
    await waitFor(() => expect(putBody).toEqual({ scenario: 'low-stress' }))
  })

  it('clears the city scenario (falls back to package defaults)', async () => {
    let putBody: unknown = null
    server.use(http.put('/api/cities/test-city/city-config/scenario', async ({ request }) => {
      putBody = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('City Configuration')
    const sel = screen.getByLabelText('scenario') as HTMLSelectElement
    fireEvent.change(sel, { target: { value: '' } })
    await waitFor(() => expect(putBody).toEqual({ scenario: null }))
  })

  it('saves a locale-fact override to the city layer', async () => {
    let putBody: unknown = null
    server.use(http.put('/api/cities/test-city/city-config/config', async ({ request }) => {
      putBody = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('City Configuration')
    const input = await screen.findByLabelText('city-default_speed')
    fireEvent.change(input, { target: { value: '30' } })
    const card = screen.getByText('Locale facts').parentElement as HTMLElement
    fireEvent.click(within(card).getByText('Save'))
    await waitFor(() => expect((putBody as { city: Record<string, unknown> }).city.default_speed).toBe(30))
  })

  it('round-trips a variables override', async () => {
    let putBody: unknown = null
    server.use(http.put('/api/cities/test-city/city-config/config', async ({ request }) => {
      putBody = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('City Configuration')
    const card = screen.getByText('Variables').parentElement as HTMLElement
    fireEvent.click(within(card).getByText('Save'))
    await waitFor(() => expect(putBody).toEqual({ variables: { max_low_stress_speed: 25 } }))
  })

  it('shows an error if a city override save is rejected', async () => {
    server.use(http.put('/api/cities/test-city/city-config/config', () =>
      HttpResponse.json({ detail: 'rulesets belong in scenarios' }, { status: 400 })))
    renderPage()
    await screen.findByText('City Configuration')
    const card = screen.getByText('Locale facts').parentElement as HTMLElement
    fireEvent.click(within(card).getByText('Save'))
    expect(await screen.findByText(/rulesets belong in scenarios/)).toBeTruthy()
  })
})
