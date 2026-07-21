import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import { MemoryRouter } from 'react-router-dom'
import DestinationCatalogEditor from '../components/DestinationCatalogEditor'
import DestinationCatalogBrowser from '../pages/DestinationCatalogBrowser'
import type { CatalogDetail, CatalogTypeEditor } from '../api/types'

function sampleType(over: Partial<CatalogTypeEditor> = {}): CatalogTypeEditor {
  return {
    name: 'cafe', display_name: 'Cafe', score_id: '', category: 'core_services',
    weight: null, clustering: 'poly', clustering_tolerance_m: 50, type: 'poi',
    enabled: true, scoring: [0.7, 0, 0],
    match: {
      nodes: [{ amenity: 'cafe', disused: '!' }],
      areas: [], exclude: [], ways: [],
    },
    human_explanation: 'cafes', score_noun: '', score_noun_singular: '',
    score_noun_access: '',
    ...over,
  }
}

const detail: CatalogDetail = {
  name: 'mine', source: 'project', editable: true, description: 'd',
  types: [sampleType()],
}

describe('DestinationCatalogEditor', () => {
  it('round-trips an existing catalog through a PUT', async () => {
    const box: { body: Record<string, unknown> | null } = { body: null }
    server.use(
      http.put('/api/destinations/catalog/mine', async ({ request }) => {
        box.body = (await request.json()) as Record<string, unknown>
        return new HttpResponse(null, { status: 204 })
      }),
    )

    render(<DestinationCatalogEditor mode="edit" initial={detail} onClose={() => {}} onSaved={() => {}} />)

    // The terse matcher decoded into editable cells.
    expect((screen.getByLabelText('type-0-nodes-row-0-tag-0') as HTMLInputElement).value).toBe('amenity')
    expect((screen.getByLabelText('type-0-nodes-row-0-value-1') as HTMLInputElement).value).toBe('!')

    fireEvent.click(screen.getByText('Save catalog'))

    await waitFor(() => expect(box.body).not.toBeNull())
    const types = box.body!.types as CatalogTypeEditor[]
    expect(types[0].name).toBe('cafe')
    // Matcher value typing preserved: present-absent encoding survives the round-trip.
    expect(types[0].match.nodes[0]).toEqual({ amenity: 'cafe', disused: '!' })
  })

  it('surfaces a server 409 on create', async () => {
    server.use(
      http.post('/api/destinations/catalogs', () =>
        HttpResponse.json({ detail: "Catalog 'x' already exists" }, { status: 409 })),
    )
    render(<DestinationCatalogEditor mode="create" initial={null} onClose={() => {}} onSaved={() => {}} />)
    fireEvent.change(screen.getByLabelText('catalog-name'), { target: { value: 'x' } })
    fireEvent.change(screen.getByLabelText('type-name-0'), { target: { value: 'cafe' } })
    fireEvent.click(screen.getByText('Save catalog'))
    expect(await screen.findByText(/already exists/)).toBeTruthy()
  })
})

describe('DestinationCatalogBrowser', () => {
  it('shows Edit/Delete for project catalogs but not bundled', async () => {
    server.use(
      http.get('/api/destinations/catalogs', () =>
        HttpResponse.json([
          { name: 'standard-bna', source: 'bundled', type_count: 13 },
          { name: 'mine', source: 'project', type_count: 1 },
        ])),
    )
    render(<MemoryRouter><DestinationCatalogBrowser /></MemoryRouter>)
    await screen.findByText('mine')
    // One Edit button (project only), bundled row has none.
    expect(screen.getAllByText('Edit')).toHaveLength(1)
    expect(screen.getByText('+ New catalog')).toBeTruthy()
  })
})

describe('DestinationCatalogEditor — copy from existing', () => {
  it('create mode keeps the seeded types but lets the name be edited and POSTs', async () => {
    const box: { body: Record<string, unknown> | null } = { body: null }
    server.use(
      http.post('/api/destinations/catalogs', async ({ request }) => {
        box.body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ name: 'mine-copy' }, { status: 201 })
      }),
    )
    // Seed = an existing catalog's detail with a suggested unique name.
    const seed: CatalogDetail = { ...detail, name: 'mine-copy' }
    render(<DestinationCatalogEditor mode="create" initial={seed} onClose={() => {}} onSaved={() => {}} />)

    const nameInput = screen.getByLabelText('catalog-name') as HTMLInputElement
    expect(nameInput.value).toBe('mine-copy')
    expect(nameInput.disabled).toBe(false) // editable in create mode
    // Seeded type carried over.
    expect((screen.getByLabelText('type-name-0') as HTMLInputElement).value).toBe('cafe')

    fireEvent.click(screen.getByText('Save catalog'))
    await waitFor(() => expect(box.body).not.toBeNull())
    expect(box.body!.name).toBe('mine-copy')
    const types = box.body!.types as CatalogTypeEditor[]
    expect(types[0].match.nodes[0]).toEqual({ amenity: 'cafe', disused: '!' })
  })
})

describe('DestinationCatalogBrowser — copy affordance', () => {
  it('offers Copy on every catalog including bundled', async () => {
    server.use(
      http.get('/api/destinations/catalogs', () =>
        HttpResponse.json([
          { name: 'standard-bna', source: 'bundled', type_count: 13 },
          { name: 'mine', source: 'project', type_count: 1 },
        ])),
    )
    render(<MemoryRouter><DestinationCatalogBrowser /></MemoryRouter>)
    await screen.findByText('mine')
    expect(screen.getAllByRole('button', { name: 'Copy' })).toHaveLength(2) // bundled + project
    expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(1) // project only
  })
})
