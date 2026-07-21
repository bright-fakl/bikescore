import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import ScenarioAttributeEditor from '../components/ScenarioAttributeEditor'
import type { ScenarioAttributeInfo } from '../api/types'

const initial: ScenarioAttributeInfo = {
  name: 'is_residential',
  extra_tags: ['maxspeed'],
  after: [],
  description: 'residential ways',
  compute: {
    name: 'is_residential',
    passes: [{
      name: 'main',
      rules: [{ id: 'r1', when: { highway: 'residential' }, set: { is_residential: true } }],
      default: { is_residential: false },
    }],
  },
}

function renderEditor(props: Partial<React.ComponentProps<typeof ScenarioAttributeEditor>> = {}) {
  return render(
    <MemoryRouter>
      <ScenarioAttributeEditor
        scenarioName="low-stress"
        initial={initial}
        onSave={() => {}}
        onCancel={() => {}}
        {...props}
      />
    </MemoryRouter>
  )
}

describe('ScenarioAttributeEditor', () => {
  it('edits compute through the structured builder — no JSON textarea, no gate selector', async () => {
    renderEditor()
    // The compute decision is rendered as structured rules…
    expect(await screen.findByText('r1')).toBeTruthy()
    expect((screen.getByLabelText('pass-name') as HTMLInputElement).value).toBe('main')
    // …not a raw-JSON textarea, and the dead applied_after gate selector is gone.
    expect(document.querySelector('textarea')).toBeNull()
    expect(screen.queryByLabelText('attribute-gate')).toBeNull()
    expect(screen.queryByLabelText('attribute-compute')).toBeNull()
    // free-form clause field (OSM tag) is an editable input seeded from the decision
    const field = screen.getByLabelText('clause-field') as HTMLInputElement
    expect(field.tagName).toBe('INPUT')
    expect(field.value).toBe('highway')
  })

  it('round-trips an edited clause through the attribute PUT', async () => {
    let saved: any = null
    server.use(http.put('/api/scenarios/low-stress/attributes/is_residential', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderEditor()
    await screen.findByText('r1')
    fireEvent.change(screen.getByLabelText('clause-value'), { target: { value: 'living_street' } })
    fireEvent.click(screen.getByText('Update'))
    await waitFor(() => expect(saved).toBeTruthy())
    // Structured edit lands in the canonical compute; metadata preserved; no gate.
    expect(saved.compute.passes[0].rules[0].when.highway).toBe('living_street')
    expect(saved.compute.passes[0].rules[0].set).toEqual({ is_residential: true })
    expect(saved.name).toBe('is_residential')
    expect(saved.extra_tags).toEqual(['maxspeed'])
    expect('applied_after' in saved).toBe(false)
  })

  it('adds a rule keyed on the attribute name and saves it', async () => {
    let saved: any = null
    server.use(http.post('/api/scenarios/low-stress/attributes', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 201 })
    }))
    render(
      <MemoryRouter>
        <ScenarioAttributeEditor scenarioName="low-stress" onSave={() => {}} onCancel={() => {}} />
      </MemoryRouter>
    )
    // A brand-new attribute: name the column, then build a rule with the builder.
    fireEvent.change(screen.getByLabelText('attribute-name'), { target: { value: 'is_alley' } })
    expect(((await screen.findByLabelText('pass-name')) as HTMLInputElement).value).toBe('main')
    fireEvent.click(screen.getByText('+ rule'))
    fireEvent.click(screen.getByRole('button', { name: 'Add attribute' }))
    await waitFor(() => expect(saved).toBeTruthy())
    expect(saved.name).toBe('is_alley')
    // "+ rule" defaults the produced column to the attribute name (outputFields).
    expect(Object.keys(saved.compute.passes[0].rules[0].set)).toContain('is_alley')
  })
  it('opens an existing primary attribute in primary mode and round-trips osm_tag', async () => {
    let saved: any = null
    server.use(http.put('/api/scenarios/low-stress/attributes/footway', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    const primary: ScenarioAttributeInfo = {
      name: 'footway', extra_tags: [], after: [], description: 'raw footway',
      osm_tag: 'footway',
    }
    renderEditor({ initial: primary })
    // Primary mode: osm_tag input seeded, and NO rule-builder (the corruption path).
    const tag = screen.getByLabelText('attribute-osm-tag') as HTMLInputElement
    expect(tag.value).toBe('footway')
    expect(screen.queryByLabelText('pass-name')).toBeNull()
    fireEvent.click(screen.getByText('Update'))
    await waitFor(() => expect(saved).toBeTruthy())
    // The osm_tag survives and no empty compute is sent (would destroy the load).
    expect(saved.osm_tag).toBe('footway')
    expect('compute' in saved).toBe(false)
  })

  it('creates a new primary attribute via the kind toggle', async () => {
    let saved: any = null
    server.use(http.post('/api/scenarios/low-stress/attributes', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 201 })
    }))
    render(
      <MemoryRouter>
        <ScenarioAttributeEditor scenarioName="low-stress" onSave={() => {}} onCancel={() => {}} />
      </MemoryRouter>
    )
    fireEvent.click(screen.getByLabelText('attribute-kind-primary'))
    fireEvent.change(screen.getByLabelText('attribute-name'), { target: { value: 'surface' } })
    fireEvent.change(screen.getByLabelText('attribute-osm-tag'), { target: { value: 'surface' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add attribute' }))
    await waitFor(() => expect(saved).toBeTruthy())
    expect(saved.name).toBe('surface')
    expect(saved.osm_tag).toBe('surface')
    expect('compute' in saved).toBe(false)
  })
})
