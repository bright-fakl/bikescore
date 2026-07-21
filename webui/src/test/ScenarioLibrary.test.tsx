import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import ScenarioLibrary from '../pages/ScenarioLibrary'

const mockScenarios = [
  { name: 'standard-bna', source: 'bundled', description: 'the default', default: true },
  { name: 'low-stress', source: 'user', description: 'custom', default: false },
]

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/test-city/scenarios']}>
      <Routes><Route path="/:slug/scenarios" element={<ScenarioLibrary />} /></Routes>
    </MemoryRouter>
  )
}

describe('ScenarioLibrary', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/scenarios', () => HttpResponse.json(mockScenarios)),
      http.get('/api/scenarios/low-stress', () => HttpResponse.json({ name: 'low-stress', content: 'stress:\n  segment_rules: {}\n' })),
    )
  })

  it('lists scenarios and marks the global default', async () => {
    renderPage()
    expect(await screen.findByText('standard-bna')).toBeTruthy()
    expect(screen.getByText('default')).toBeTruthy()
    expect(screen.getByText('low-stress')).toBeTruthy()
  })

  it('only allows deleting user scenarios', async () => {
    renderPage()
    await screen.findByText('low-stress')
    // bundled standard-bna has no Delete; user low-stress does
    const deletes = screen.queryAllByText('Delete')
    expect(deletes.length).toBe(1)
  })

  it('built-in scenarios expose View + Copy, not Open editor/Edit', async () => {
    renderPage()
    await screen.findByText('standard-bna')
    // bundled row's primary action is View (read-only), plus Copy.
    expect(screen.getByText('View')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Copy' }).length).toBe(1)
    // The editing affordance ("Open editor") belongs only to the user row.
    expect(screen.queryAllByText('Open editor').length).toBe(1)
    expect(screen.getAllByRole('button', { name: 'Edit' }).length).toBe(1)
  })

  it('shows per-entry sets summary on expand', async () => {
    renderPage()
    await screen.findByText('low-stress')
    // expand the user scenario row (▸ toggle is the first button in its row)
    const row = screen.getByText('low-stress').closest('div')!.parentElement!
    fireEvent.click(row.querySelector('button')!)
    expect(await screen.findByText(/stress:/)).toBeTruthy()
  })

  it('creates a new scenario', async () => {
    let posted: unknown = null
    server.use(http.post('/api/scenarios', async ({ request }) => {
      posted = await request.json()
      return HttpResponse.json({ name: 'fresh', content: '' }, { status: 201 })
    }))
    renderPage()
    await screen.findByText('low-stress')
    fireEvent.click(screen.getByText('New scenario'))
    fireEvent.change(screen.getByLabelText('scenario-name'), { target: { value: 'fresh' } })
    fireEvent.change(screen.getByLabelText('scenario-content'), { target: { value: 'imputation:\n  city_default_speed: 20\n' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect((posted as { name: string }).name).toBe('fresh'))
  })
})
