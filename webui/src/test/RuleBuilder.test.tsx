import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import RuleBuilder from '../pages/RuleBuilder'

const mockCatalog = {
  ruleset: 'stress_segment',
  fields: [
    { name: 'adj_fc', kind: 'frame', type: 'enum', domain: null, provider: null },
    { name: 'speed_limit', kind: 'frame', type: 'int', domain: null, provider: null },
  ],
  ops: ['eq', 'ne', 'in', 'not_in', 'present', 'absent', 'is_null', 'lt', 'le', 'gt', 'ge'],
  unary_ops: ['present', 'absent', 'is_null'],
  list_ops: ['in', 'not_in'],
}
const mockDecision = {
  ruleset: 'stress_segment',
  // canonical view, kept for parity with the endpoint shape
  decision: {
    name: 'segment_stress',
    passes: [{
      name: 'main',
      table: {
        rules: [{ id: 'r1', when: [{ field: 'adj_fc', op: 'eq', value: 'primary' }], set: { ft_seg_stress: 3 } }],
        default: null,
      },
    }],
  },
  // Phase 35m — the terse form the builder reads/edits.
  terse: {
    name: 'segment_stress',
    passes: [{ name: 'main', rules: [{ id: 'r1', when: { adj_fc: 'primary' }, set: { ft_seg_stress: 3 } }] }],
  },
  is_custom: false,
  output_fields: ['ft_seg_stress'],
  referenced_fields: ['adj_fc'],
  field_values: { adj_fc: ['primary', 'secondary'] },
}
const userScenarios = [{ name: 'low-stress', source: 'user', description: '', default: false }]

function renderPage(initial = '/test-city/rules/stress_segment?scenario=low-stress') {
  return render(
    <MemoryRouter initialEntries={[initial]}>
      <Routes><Route path="/:slug/rules/:ruleset" element={<RuleBuilder />} /></Routes>
    </MemoryRouter>
  )
}

describe('RuleBuilder', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/rules/catalog/stress_segment', () => HttpResponse.json(mockCatalog)),
      http.get('/api/scenarios/low-stress/rules/stress_segment/decision', () => HttpResponse.json(mockDecision)),
      http.get('/api/scenarios', () => HttpResponse.json(userScenarios)),
      http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({ ok: true, issues: [] })),
    )
  })

  it('renders rules with field/op/value pickers and enum dropdown', async () => {
    renderPage()
    expect(await screen.findByText('r1')).toBeTruthy()
    const field = screen.getByLabelText('clause-field') as HTMLSelectElement
    const op = screen.getByLabelText('clause-op') as HTMLSelectElement
    const value = screen.getByLabelText('clause-value') as HTMLSelectElement
    // structured pickers, not free text
    expect(field.tagName).toBe('SELECT')
    expect(op.tagName).toBe('SELECT')
    // enum value dropdown sourced from field domain / observed candidates
    expect(value.tagName).toBe('SELECT')
    expect(Array.from(value.options).map(o => o.value)).toContain('secondary')
  })

  it('has no raw-expression text editor', async () => {
    renderPage()
    await screen.findByText('r1')
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('surfaces a crafted validation error inline', async () => {
    server.use(http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({
      ok: false,
      issues: [{ severity: 'error', code: 'unknown-field', message: "field 'bogus' not in catalog", rule: 'r1' }],
    })))
    renderPage()
    await screen.findByText('r1')
    expect(await screen.findByTestId('issue-error')).toBeTruthy()
  })

  it('adds and removes passes, sweep vars, and named sets', async () => {
    let saved: any = null
    server.use(http.put('/api/scenarios/low-stress/rules/stress_segment', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('r1')

    // Add a named set, a second pass, and a sweep var on the first pass.
    fireEvent.change(screen.getByLabelText('new-set-name'), { target: { value: 'lesser_fcs' } })
    fireEvent.click(screen.getByText('+ set'))
    fireEvent.click(screen.getByText('+ pass'))
    fireEvent.change(screen.getByLabelText('new-for-var-0'), { target: { value: 'dir' } })
    fireEvent.click(screen.getAllByText('+ for')[0])

    // The sweep var renders an editable badge; give it values.
    fireEvent.change(await screen.findByLabelText('for-dir'), { target: { value: 'ft, tf' } })

    fireEvent.click(screen.getByText('Save to scenario'))
    fireEvent.change(screen.getByLabelText('save-target'), { target: { value: 'low-stress' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect(saved).toBeTruthy())
    const doc = (saved as { decision: any }).decision
    expect(doc.sets).toEqual({ lesser_fcs: [] })
    expect(doc.passes).toHaveLength(2)
    expect(doc.passes[0].for).toEqual({ dir: ['ft', 'tf'] })

    // Remove the set, the sweep var, and the new pass.
    fireEvent.click(screen.getByLabelText('remove-set-lesser_fcs'))
    fireEvent.click(screen.getByLabelText('remove-for-dir'))
    fireEvent.click(screen.getByLabelText('remove-pass-1'))
    fireEvent.click(screen.getByText('Save to scenario'))
    fireEvent.change(screen.getByLabelText('save-target'), { target: { value: 'low-stress' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => {
      const d = (saved as { decision: any }).decision
      return d.passes.length === 1 && d.sets === undefined
    })
    const after = (saved as { decision: any }).decision
    expect(after.passes).toHaveLength(1)
    expect(after.sets).toBeUndefined()
    expect(after.passes[0].for).toBeUndefined()
  })

  it('warns on empty passes, sweep vars, and named sets', async () => {
    renderPage()
    await screen.findByText('r1')
    // A fresh pass has no rules → empty-pass warning.
    fireEvent.click(screen.getByText('+ pass'))
    await waitFor(() => expect(screen.getAllByTestId('structure-warning').length).toBeGreaterThan(0))
    expect(screen.getAllByTestId('structure-warning').some(e => e.textContent?.includes('empty-pass'))).toBe(true)
    // An added-but-unfilled sweep var → empty-sweep warning.
    fireEvent.change(screen.getByLabelText('new-for-var-0'), { target: { value: 'dir' } })
    fireEvent.click(screen.getAllByText('+ for')[0])
    await waitFor(() => expect(
      screen.getAllByTestId('structure-warning').some(e => e.textContent?.includes('empty-sweep'))
    ).toBe(true))
    // Fill the sweep values → that warning clears.
    fireEvent.change(screen.getByLabelText('for-dir'), { target: { value: 'ft, tf' } })
    await waitFor(() => expect(
      screen.queryAllByTestId('structure-warning').some(e => e.textContent?.includes('empty-sweep'))
    ).toBe(false))
  })

  it('saves the ruleset into a scenario', async () => {
    let saved: unknown = null
    server.use(http.put('/api/scenarios/low-stress/rules/stress_segment', async ({ request }) => {
      saved = await request.json()
      return new HttpResponse(null, { status: 204 })
    }))
    renderPage()
    await screen.findByText('r1')
    fireEvent.click(screen.getByText('Save to scenario'))
    fireEvent.change(screen.getByLabelText('save-target'), { target: { value: 'low-stress' } })
    fireEvent.click(screen.getByText('Save'))
    await waitFor(() => expect((saved as { decision: unknown }).decision).toBeTruthy())
  })
})

// ── Phase 36g — nested rules, block sweeps, predicates, use:, round-trip ───────

const nestedTerse = {
  name: 'segment_stress',
  sets: { primary_fcs: ['primary', 'primary_link'] },
  predicates: { is_slow: { speed_limit: { le: 25 } } },
  passes: [{
    name: 'seg_stress',
    for: { dir: ['ft', 'tf'] },
    rules: [
      { id: 'motorway', when: { adj_fc: '$motorway_fcs' }, set: { '<dir>_seg_stress': 3 } },
      {
        for: { fcg: ['primary'] },
        when: { adj_fc: '$<fcg>_fcs' },
        rules: [
          { id: '<fcg>_track', when: { '<dir>_bike_infra': 'track' }, set: { '<dir>_seg_stress': 1 } },
          { id: '<fcg>_default', set: { '<dir>_seg_stress': 3 } },
        ],
      },
    ],
  }],
}
const nestedDecision = {
  ruleset: 'stress_segment',
  decision: { name: 'segment_stress', passes: [{ name: 'seg_stress', table: { rules: [], default: null } }] },
  terse: nestedTerse,
  is_custom: true,
  output_fields: ['ft_seg_stress'],
  referenced_fields: ['adj_fc'],
  field_values: {},
}

function useNested() {
  server.use(http.get('/api/scenarios/low-stress/rules/stress_segment/decision',
    () => HttpResponse.json(nestedDecision)))
}
function captureSave() {
  const box: { doc: any } = { doc: null }
  server.use(http.put('/api/scenarios/low-stress/rules/stress_segment', async ({ request }) => {
    box.doc = (await request.json() as { decision: any }).decision
    return new HttpResponse(null, { status: 204 })
  }))
  return box
}
async function saveViaModal() {
  fireEvent.click(screen.getByText('Save to scenario'))
  fireEvent.change(screen.getByLabelText('save-target'), { target: { value: 'low-stress' } })
  fireEvent.click(screen.getByText('Save'))
}

describe('RuleBuilder — terse constructs (Phase 36g)', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/rules/catalog/stress_segment', () => HttpResponse.json(mockCatalog)),
      http.get('/api/scenarios/low-stress/rules/stress_segment/decision', () => HttpResponse.json(mockDecision)),
      http.get('/api/scenarios', () => HttpResponse.json(userScenarios)),
      http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({ ok: true, issues: [] })),
    )
  })

  it('renders a nested scope-gated rule with a block sweep and a scope default', async () => {
    useNested()
    renderPage()
    await screen.findByText('motorway')
    expect(screen.getByTestId('scope-node')).toBeTruthy()
    expect(screen.getByTestId('block-for')).toBeTruthy()
    // The `when`-less child is shown as the scope default.
    expect(screen.getByTestId('default-badge')).toBeTruthy()
  })

  it('round-trips a nested + swept doc verbatim on save (no flattening)', async () => {
    useNested()
    const box = captureSave()
    renderPage()
    await screen.findByText('motorway')
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc).toEqual(nestedTerse)
  })

  it('edits a block-sweep dimension across the swept sub-tree', async () => {
    useNested()
    const box = captureSave()
    renderPage()
    await screen.findByText('motorway')
    fireEvent.change(screen.getByLabelText('block-for-fcg'), { target: { value: 'primary, secondary' } })
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc.passes[0].rules[1].for.fcg).toEqual(['primary', 'secondary'])
  })

  it('adds a scope with a nested child rule and saves nested terse', async () => {
    const box = captureSave()
    renderPage()  // starts from the flat mockDecision
    await screen.findByText('r1')
    // Add a scope to the first pass, then a leaf child inside it.
    fireEvent.click(screen.getAllByText('+ scope')[0])
    const scopeEl = await screen.findByTestId('scope-node')
    fireEvent.click(within(scopeEl).getByText('+ rule'))  // the scope's "+ rule", not the pass header's
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    const scope = box.doc.passes[0].rules.find((r: any) => Array.isArray(r.rules))
    expect(scope).toBeTruthy()
    expect(scope.rules.length).toBe(1)
    expect(scope.rules[0].set).toBeTruthy()
  })

  it('toggles a predicate `use:` reference on a rule', async () => {
    useNested()
    const box = captureSave()
    renderPage()
    await screen.findByText('motorway')
    expect(screen.getByTestId('predicates-panel')).toBeTruthy()
    // Toggle the `is_slow` predicate onto the motorway leaf (first use-is_slow chip).
    fireEvent.click(screen.getAllByLabelText('use-is_slow')[0])
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc.passes[0].rules[0].when.use).toEqual(['is_slow'])
  })

  it('warns when a scope node has no children', async () => {
    const box = captureSave()
    renderPage()
    await screen.findByText('r1')
    fireEvent.click(screen.getAllByText('+ scope')[0])
    await waitFor(() => expect(
      screen.getAllByTestId('structure-warning').some(e => e.textContent?.includes('empty-scope'))
    ).toBe(true))
    expect(box.doc).toBeNull()
  })
})

// ── Phase 37 — zip (paired) for: sweep editor ─────────────────────────────────

const zipTerse = {
  name: 'segment_stress',
  passes: [{
    name: 'main',
    rules: [
      {
        for: [{ dir: 'ft', side: 'left' }, { dir: 'tf', side: 'right' }],
        rules: [
          { id: '<dir>_sharrow', when: { 'cycleway:<side>': 'shared_lane' }, set: { '<dir>_x': 'sharrow' } },
        ],
      },
    ],
  }],
}
const zipDecision = {
  ruleset: 'stress_segment',
  decision: { name: 'segment_stress', passes: [{ name: 'main', table: { rules: [], default: null } }] },
  terse: zipTerse,
  is_custom: true,
  output_fields: ['ft_x'],
  referenced_fields: [],
  field_values: {},
}
function useZip() {
  server.use(http.get('/api/scenarios/low-stress/rules/stress_segment/decision',
    () => HttpResponse.json(zipDecision)))
}

describe('RuleBuilder — zip (paired) sweeps (Phase 37)', () => {
  beforeEach(() => {
    server.use(
      http.get('/api/rules/catalog/stress_segment', () => HttpResponse.json(mockCatalog)),
      http.get('/api/scenarios/low-stress/rules/stress_segment/decision', () => HttpResponse.json(mockDecision)),
      http.get('/api/scenarios', () => HttpResponse.json(userScenarios)),
      http.post('/api/rules/stress_segment/validate', () => HttpResponse.json({ ok: true, issues: [] })),
    )
  })

  it('renders a zip sweep as a bindings table', async () => {
    useZip()
    renderPage()
    await screen.findByText(/_sharrow/)
    expect(screen.getByTestId('zip-for')).toBeTruthy()
    // one row per binding
    expect(screen.getAllByTestId('zip-binding')).toHaveLength(2)
    // columns = union of binding vars
    expect((screen.getByLabelText('zip-cell-blk-0-0-0-dir') as HTMLInputElement).value).toBe('ft')
    expect((screen.getByLabelText('zip-cell-blk-0-0-1-side') as HTMLInputElement).value).toBe('right')
  })

  it('round-trips a zip doc verbatim on save (no flattening)', async () => {
    useZip()
    const box = captureSave()
    renderPage()
    await screen.findByText(/_sharrow/)
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc).toEqual(zipTerse)
  })

  it('edits a binding cell', async () => {
    useZip()
    const box = captureSave()
    renderPage()
    await screen.findByText(/_sharrow/)
    fireEvent.change(screen.getByLabelText('zip-cell-blk-0-0-0-dir'), { target: { value: 'XX' } })
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc.passes[0].rules[0].for[0].dir).toBe('XX')
  })

  it('adds and removes a binding row', async () => {
    useZip()
    const box = captureSave()
    renderPage()
    await screen.findByText(/_sharrow/)
    fireEvent.click(screen.getByText('+ binding'))
    await waitFor(() => expect(screen.getAllByTestId('zip-binding')).toHaveLength(3))
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc.passes[0].rules[0].for).toHaveLength(3)
    expect(box.doc.passes[0].rules[0].for[2]).toEqual({ dir: '', side: '' })  // seeded with existing columns

    // remove the new (3rd) binding
    fireEvent.click(screen.getByLabelText('zip-remove-binding-blk-0-0-2'))
    await saveViaModal()
    await waitFor(() => box.doc.passes[0].rules[0].for.length === 2)
    expect(box.doc.passes[0].rules[0].for).toHaveLength(2)
  })

  it('adds and removes a var column across all bindings', async () => {
    useZip()
    const box = captureSave()
    renderPage()
    await screen.findByText(/_sharrow/)
    fireEvent.change(screen.getByLabelText('zip-add-var-blk-0-0'), { target: { value: 'gate' } })
    fireEvent.click(screen.getByText('+ var'))
    await saveViaModal()
    await waitFor(() => expect(box.doc).toBeTruthy())
    expect(box.doc.passes[0].rules[0].for[0]).toEqual({ dir: 'ft', side: 'left', gate: '' })
    expect(box.doc.passes[0].rules[0].for[1]).toEqual({ dir: 'tf', side: 'right', gate: '' })

    fireEvent.click(screen.getByLabelText('zip-remove-var-blk-0-0-gate'))
    await saveViaModal()
    await waitFor(() => box.doc.passes[0].rules[0].for[0].gate === undefined)
    expect(box.doc.passes[0].rules[0].for[0]).toEqual({ dir: 'ft', side: 'left' })
  })

  it('warns on an empty / ragged zip sweep', async () => {
    useZip()
    renderPage()
    await screen.findByText(/_sharrow/)
    // delete both bindings → empty-zip warning
    fireEvent.click(screen.getByLabelText('zip-remove-binding-blk-0-0-1'))
    fireEvent.click(screen.getByLabelText('zip-remove-binding-blk-0-0-0'))
    await waitFor(() => expect(
      screen.getAllByTestId('structure-warning').some(e => e.textContent?.includes('empty-zip'))
    ).toBe(true))
  })
})
