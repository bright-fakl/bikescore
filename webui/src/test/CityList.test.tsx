import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import CityList from '../pages/CityList'

const mockCities = [
  {
    slug: 'washington-district-of-columbia',
    name: 'Washington',
    region: 'District of Columbia',
    country: 'united states',
    fips: '1150000',
    tag: null,
    geofabrik_region: null,
    project_dir: '/data/dc',
    runs: [],
    cache_size_mb: 0,
  },
  {
    slug: 'aspen-colorado',
    name: 'Aspen',
    region: 'Colorado',
    country: 'united states',
    fips: null,
    tag: null,
    geofabrik_region: null,
    project_dir: '/data/aspen',
    runs: [],
    cache_size_mb: 0,
  },
]

describe('CityList', () => {
  it('renders cities from API', async () => {
    server.use(http.get('/api/cities', () => HttpResponse.json(mockCities)))
    render(<MemoryRouter><CityList /></MemoryRouter>)
    // Use regex to handle text broken across elements
    expect(await screen.findByText(/Washington/)).toBeTruthy()
    expect(screen.getByText(/Aspen/)).toBeTruthy()
  })

  it('shows empty state when no cities', async () => {
    server.use(http.get('/api/cities', () => HttpResponse.json([])))
    render(<MemoryRouter><CityList /></MemoryRouter>)
    expect(await screen.findByText(/No cities yet/)).toBeTruthy()
  })

  it('shows error when API fails', async () => {
    server.use(
      http.get('/api/cities', () => new HttpResponse(null, { status: 500 })),
    )
    render(<MemoryRouter><CityList /></MemoryRouter>)
    // Error message or state should appear after loading
    expect(await screen.findByText(/500|error|Error/i)).toBeTruthy()
  })

  it('shows Add City button', async () => {
    server.use(http.get('/api/cities', () => HttpResponse.json([])))
    render(<MemoryRouter><CityList /></MemoryRouter>)
    await screen.findByText(/No cities yet/)
    expect(screen.getByText('+ Add City')).toBeTruthy()
  })
})
