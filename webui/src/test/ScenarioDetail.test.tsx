import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import ScenarioDetail from '../pages/ScenarioDetail'

const mockScenarios = [
  { name: 'low-stress', source: 'user', description: 'custom', default: false, type: 'sparse' },
]

const mockCatalog = {
  ruleset: 'stress_segment',
  fields: [{ name: 'highway', kind: 'frame', type: 'enum', domain: null, provider: null }],
  ops: ['eq', 'ne', 'in', 'not_in', 'present', 'absent', 'is_null'],
  unary_ops: ['present', 'absent', 'is_null'],
  list_ops: ['in', 'not_in'],
}
const mockDecision = {
  ruleset: 'stress_segment',
  decision: {
    name: 'stress_segment',
    passes: [{
      name: 'main',
      table: {
        rules: [{ id: 'fc1', when: [{ field: 'highway', op: 'eq', value: 'primary' }], set: { stress_segment: 'arterial' } }],
        default: null,
      },
    }],
  },
  terse: {
    name: 'stress_segment',
    passes: [{ name: 'main', rules: [{ id: 'fc1', when: { highway: 'primary' }, set: { stress_segment: 'arterial' } }] }],
  },
  is_custom: false,
  output_fields: ['stress_segment'],
  referenced_fields: ['highway'],
  field_values: {},
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/_/scenarios/low-stress']}>
      <Routes><Route path="/_/scenarios/:name" element={<ScenarioDetail />} /></Routes>
    </MemoryRouter>
  )
}

describe('ScenarioDetail', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/scenarios', () => HttpResponse.json(mockScenarios)),
      http.get('/api/rules/catalog/stress_segment', () => HttpResponse.json(mockCatalog)),
      http.get('/api/scenarios/low-stress/rules/stress_segment/decision', () => HttpResponse.json(mockDecision)),
      http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({ ok: true, issues: [] })),
      http.get('/api/scenarios/low-stress/attributes/effective', () => HttpResponse.json({
        declared: [
          { name: 'is_bike', applied_after: '', extra_tags: [], after: [], description: null, compute: {} },
        ],
        effective: [
          { name: 'one_way_car', origin: 'inherited', type: 'built-in', extra_tags: [], after: [], description: null },
          { name: 'is_bike', origin: 'overridden', type: 'custom', extra_tags: [], after: [], description: null },
        ],
      })),
      http.get('/api/destinations/catalogs', () => HttpResponse.json([
        { name: 'standard', source: 'bundled', type_count: 9 },
      ])),
      http.get('/api/scenarios/low-stress/destinations', () => HttpResponse.json({
        declared: null,
        effective: [{ name: 'supermarket', display_name: 'Supermarket', category: 'core_services', enabled: true, weight: 1 }],
      })),
      http.get('/api/scenarios/low-stress/config', () => HttpResponse.json({
        declared: { scoring: { people: 15, category_weights: { retail: 85 } } },
        effective: {
          scoring: { people: 15, category_weights: { retail: 85 } },
          graph: { low_stress_threshold: 1, extra_thresholds: [], link_stress_model: 'max' },
          connectivity: { low_stress_ratio: 1.4 }, globals: { max_trip_distance: 2680 },
          city: { country: 'us' }, variables: {}, intersection_attributes: [],
        },
      })),
      http.get('/api/scenarios/low-stress/raw', () => HttpResponse.json({ name: 'low-stress', content: 'type: sparse\nscoring:\n  people: 15\n' })),
    )
  })

  it('renders the four editor tabs and loads the Rules tab decision', async () => {
    renderPage()
    expect(await screen.findByText('Rules')).toBeTruthy()
    expect(screen.getByText('Attributes')).toBeTruthy()
    expect(screen.getByText('Destinations')).toBeTruthy()
    expect(screen.getByText('Config')).toBeTruthy()
    // Rules tab is default → embedded RuleBuilder loads the stress_segment decision.
    expect(await screen.findByText('fc1')).toBeTruthy()
  })

  it('Attributes tab shows inherited + overridden attributes and the intersection section', async () => {
    renderPage()
    fireEvent.click(await screen.findByText('Attributes'))
    // Built-in attribute surfaces, badged inherited; the declared one is overridden.
    expect(await screen.findByText('one_way_car')).toBeTruthy()
    expect(await screen.findByText('is_bike')).toBeTruthy()
    expect(screen.getAllByText('inherited').length).toBeGreaterThan(0)
    expect(screen.getAllByText('overridden').length).toBeGreaterThan(0)
    // Intersection attributes moved out of Config into the Attributes surface.
    expect(await screen.findByText(/Intersection attributes \(mandated/)).toBeTruthy()
  })

  it('loads effective destinations when the Destinations tab is selected', async () => {
    renderPage()
    fireEvent.click(await screen.findByText('Destinations'))
    expect(await screen.findByText('supermarket')).toBeTruthy()
  })

  it('Config tab renders structured editors with inherited/overridden badges', async () => {
    renderPage()
    fireEvent.click(await screen.findByText('Config'))
    expect(await screen.findByText('Scoring weights')).toBeTruthy()
    expect(screen.getByText('Graph')).toBeTruthy()
    // scoring is declared → overridden; graph is not → inherited.
    expect(screen.getAllByText('overridden').length).toBeGreaterThan(0)
    expect(screen.getAllByText('inherited').length).toBeGreaterThan(0)
  })

  it('reveals a raw-YAML textarea behind the advanced toggle', async () => {
    renderPage()
    fireEvent.click(await screen.findByText('Advanced (raw YAML)'))
    const ta = await screen.findByLabelText('raw-yaml') as HTMLTextAreaElement
    await waitFor(() => expect(ta.value).toContain('type: sparse'))
  })
})

describe('ScenarioDetail (read-only built-in)', () => {
  const builtin = [
    { name: 'standard-bna', source: 'bundled', description: 'the default', default: true, type: 'sparse' },
  ]
  beforeEach(() => {
    server.use(
      http.get('/api/scenarios', () => HttpResponse.json(builtin)),
      http.get('/api/rules/catalog/stress_segment', () => HttpResponse.json(mockCatalog)),
      http.get('/api/scenarios/standard-bna/rules/stress_segment/decision', () => HttpResponse.json(mockDecision)),
      http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({ ok: true, issues: [] })),
    )
  })

  function renderBuiltin() {
    return render(
      <MemoryRouter initialEntries={['/_/scenarios/standard-bna']}>
        <Routes><Route path="/_/scenarios/:name" element={<ScenarioDetail />} /></Routes>
      </MemoryRouter>
    )
  }

  it('shows a read-only banner with a "Copy to edit" action', async () => {
    renderBuiltin()
    expect(await screen.findByText('Copy to edit')).toBeTruthy()
  })

  it('exposes no Save/Add affordances on the Rules tab', async () => {
    renderBuiltin()
    // Rules tab is the default; embedded RuleBuilder loads the decision.
    expect(await screen.findByText('fc1')).toBeTruthy()
    // No mutating controls anywhere in the read-only view.
    expect(screen.queryByText('Save')).toBeNull()
    expect(screen.queryByText('+ rule')).toBeNull()
    expect(screen.queryByText('+ clause')).toBeNull()
    expect(screen.queryByLabelText('rule-remove')).toBeNull()
    // Inspection still works: the Analyse button remains.
    expect(screen.getByText('Analyse')).toBeTruthy()
  })
})
