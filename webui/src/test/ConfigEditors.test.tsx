import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import CategoryWeightsEditor from '../components/config/CategoryWeightsEditor'
import GraphConfigEditor from '../components/config/GraphConfigEditor'
import VariablesEditor from '../components/config/VariablesEditor'
import IntersectionAttributesEditor from '../components/config/IntersectionAttributesEditor'

const WEIGHTS = { opportunity: 20, core_services: 20, retail: 15, recreation: 20, transit: 10 }

/** Capture the JSON body of the next PUT /scenarios/:name/config. */
function capturePut(): { body: Record<string, unknown> | null } {
  const box: { body: Record<string, unknown> | null } = { body: null }
  server.use(
    http.put('/api/scenarios/:name/config', async ({ request }) => {
      box.body = (await request.json()) as Record<string, unknown>
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return box
}

describe('CategoryWeightsEditor', () => {
  it('allows save at 100 and blocks save when total ≠ 100', () => {
    render(<CategoryWeightsEditor target={{ kind: 'scenario', name: 's' }} people={15} weights={WEIGHTS} />)
    const save = screen.getByText('Save') as HTMLButtonElement
    expect(save.disabled).toBe(false) // 15 + 85 = 100

    fireEvent.change(screen.getByLabelText('weight-retail'), { target: { value: '0' } })
    expect(screen.getByText(/Total: 85/)).toBeTruthy()
    expect((screen.getByText('Save') as HTMLButtonElement).disabled).toBe(true)
  })

  it('surfaces the server 400 message', async () => {
    server.use(
      http.put('/api/scenarios/:name/config', () =>
        HttpResponse.json({ detail: 'scoring weights must sum to 100' }, { status: 400 })),
    )
    render(<CategoryWeightsEditor target={{ kind: 'scenario', name: 's' }} people={15} weights={WEIGHTS} />)
    fireEvent.click(screen.getByText('Save'))
    expect(await screen.findByText(/must sum to 100/)).toBeTruthy()
  })

  it('can add a new category row', () => {
    render(<CategoryWeightsEditor target={{ kind: 'scenario', name: 's' }} people={15} weights={WEIGHTS} />)
    fireEvent.change(screen.getByLabelText('new-category'), { target: { value: 'novelcat' } })
    fireEvent.click(screen.getByText('+ Add'))
    expect(screen.getByLabelText('weight-novelcat')).toBeTruthy()
  })
})

describe('GraphConfigEditor', () => {
  const graph = { low_stress_threshold: 1, extra_thresholds: [], link_stress_model: 'max' }

  it('limits link_stress_model to the three allowed values', () => {
    render(<GraphConfigEditor target={{ kind: 'scenario', name: 's' }} graph={graph} />)
    const select = screen.getByLabelText('link_stress_model') as HTMLSelectElement
    const opts = Array.from(select.options).map(o => o.value)
    expect(opts).toEqual(['max', 'segment_only', 'sum'])
  })

  it('saves the chosen model', async () => {
    const box = capturePut()
    render(<GraphConfigEditor target={{ kind: 'scenario', name: 's' }} graph={graph} />)
    fireEvent.change(screen.getByLabelText('link_stress_model'), { target: { value: 'sum' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(box.body).not.toBeNull())
    expect((box.body!.graph as Record<string, unknown>).link_stress_model).toBe('sum')
  })
})

describe('VariablesEditor', () => {
  it('add/edit round-trips through the config endpoint', async () => {
    const box = capturePut()
    render(<VariablesEditor target={{ kind: 'scenario', name: 's' }} variables={{ existing: 5 }} />)
    fireEvent.click(screen.getByText('+ Add variable'))
    fireEvent.change(screen.getByLabelText('var-key-1'), { target: { value: 'max_speed' } })
    fireEvent.change(screen.getByLabelText('var-value-1'), { target: { value: '25' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(box.body).not.toBeNull())
    expect(box.body!.variables).toEqual({ existing: 5, max_speed: 25 })
  })

  it('blocks save on a duplicate/empty key', () => {
    render(<VariablesEditor target={{ kind: 'scenario', name: 's' }} variables={{ a: 1 }} />)
    fireEvent.click(screen.getByText('+ Add variable')) // empty key
    expect((screen.getByText('Save') as HTMLButtonElement).disabled).toBe(true)
  })

  it('offers to declare an undeclared $var: and persists only on the explicit click', async () => {
    const box = capturePut()
    render(<VariablesEditor target={{ kind: 'scenario', name: 's' }} variables={{}}
      undeclared={{ max_speed: ["stress_segment rule 'r0'"] }} />)
    expect(screen.getByText(/Referenced but not declared/)).toBeTruthy()
    expect(box.body).toBeNull() // nothing written without the click
    fireEvent.click(screen.getByLabelText('add-var-max_speed'))
    await waitFor(() => expect(box.body).not.toBeNull())
    expect(box.body!.variables as Record<string, unknown>).toHaveProperty('max_speed')
  })

  it('shows the orphan-override advisory', () => {
    render(<VariablesEditor target={{ kind: 'scenario', name: 's' }} variables={{ ghost: 1 }}
      orphans={['ghost']} />)
    expect(screen.getByText(/Override has no effect/)).toBeTruthy()
  })
})

describe('IntersectionAttributesEditor', () => {
  const attrs = [
    { name: 'signalized', enabled: true, match: [{ highway: 'traffic_signals' }] },
  ]

  it('edits a matcher value and persists the full list', async () => {
    const box = capturePut()
    render(<IntersectionAttributesEditor target={{ kind: 'scenario', name: 's' }} attributes={attrs} />)
    fireEvent.change(screen.getByLabelText('attr-0-row-0-value-0'), { target: { value: 'signal' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(box.body).not.toBeNull())
    const sent = box.body!.intersection_attributes as { match: Record<string, unknown>[] }[]
    expect(sent[0].match[0]).toEqual({ highway: 'signal' })
  })

  it('decodes a present (blank value) tag back to null on save', async () => {
    const box = capturePut()
    render(<IntersectionAttributesEditor target={{ kind: 'scenario', name: 's' }}
      attributes={[{ name: 'a', enabled: true, match: [{ oneway: null }] }]} />)
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(box.body).not.toBeNull())
    const sent = box.body!.intersection_attributes as { match: Record<string, unknown>[] }[]
    expect(sent[0].match[0]).toEqual({ oneway: null })
  })

  it('locks delete and disable for the server-declared required attributes and badges them', () => {
    // The mandated set is owned by core and published per-attribute as `required`
    // (index §8.2) — the editor honours that flag, it does not hardcode the names.
    const required = [
      { name: 'signalized', enabled: true, required: true, match: [{ highway: 'traffic_signals' }] },
      { name: 'stop', enabled: true, required: true, match: [{ highway: 'stop' }] },
      { name: 'rrfb', enabled: true, required: true, match: [{ flashing_lights: 'yes' }] },
      { name: 'island', enabled: true, required: true, match: [{ crossing_island: 'yes' }] },
    ]
    render(<IntersectionAttributesEditor target={{ kind: 'scenario', name: 's' }} attributes={required} />)
    required.forEach((_, i) => {
      expect(screen.queryByLabelText(`remove-attr-${i}`)).toBeNull()
      expect((screen.getByLabelText(`attr-enabled-${i}`) as HTMLInputElement).disabled).toBe(true)
      expect(screen.getByLabelText(`attr-required-${i}`)).toBeTruthy()
      // matcher cells stay editable
      expect((screen.getByLabelText(`attr-${i}-row-0-value-0`) as HTMLInputElement).disabled).toBe(false)
    })
  })

  it('keeps a required attribute matcher editable and saveable', async () => {
    const box = capturePut()
    render(<IntersectionAttributesEditor target={{ kind: 'scenario', name: 's' }} attributes={attrs} />)
    fireEvent.change(screen.getByLabelText('attr-0-row-0-value-0'), { target: { value: 'signal' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(box.body).not.toBeNull())
    const sent = box.body!.intersection_attributes as { name: string; match: Record<string, unknown>[] }[]
    expect(sent[0].name).toBe('signalized')
    expect(sent[0].match[0]).toEqual({ highway: 'signal' })
  })

  it('leaves a custom (non-required) attribute deletable and disablable', () => {
    render(<IntersectionAttributesEditor target={{ kind: 'scenario', name: 's' }}
      attributes={[{ name: 'custom_marker', enabled: true, match: [{ foo: 'bar' }] }]} />)
    expect(screen.getByLabelText('remove-attr-0')).toBeTruthy()
    expect((screen.getByLabelText('attr-enabled-0') as HTMLInputElement).disabled).toBe(false)
    expect(screen.queryByLabelText('attr-required-0')).toBeNull()
  })
})
