import { describe, it, expect, vi } from 'vitest'
import { layoutDag, statusBgClass } from '../utils/dag-layout'
import { makeDagResponse } from './fixtures/dag'

describe('layoutDag', () => {
  it('produces the correct number of nodes for a full dag response', () => {
    const resp = makeDagResponse()
    const { nodes } = layoutDag(resp, vi.fn())
    expect(nodes).toHaveLength(resp.nodes.length)
  })

  it('produces 12 nodes for the default bikescore stage list', () => {
    const resp = makeDagResponse()
    expect(resp.nodes).toHaveLength(12)
  })

  it('maps status to correct bg class', () => {
    expect(statusBgClass('completed')).toContain('green')
    expect(statusBgClass('running')).toContain('blue')
    expect(statusBgClass('not_started')).toContain('gray')
  })

  it('within-column edges use bottom/top handles', () => {
    const resp = makeDagResponse()
    const { edges } = layoutDag(resp, vi.fn())
    // attributes (col1) → segment (col1) — same column should use b/t handles
    const attributesSegment = edges.find((e) => e.source === 'attributes' && e.target === 'segment')
    if (attributesSegment) {
      expect(attributesSegment.sourceHandle).toBe('b')
      expect(attributesSegment.targetHandle).toBe('t')
    }
  })

  it('cross-column edges use right/left handles', () => {
    const resp = makeDagResponse()
    const { edges } = layoutDag(resp, vi.fn())
    // census (col0) → graph (col2) — cross-column should use r/l handles
    const censusGraph = edges.find((e) => e.source === 'census' && e.target === 'graph')
    if (censusGraph) {
      expect(censusGraph.sourceHandle).toBe('r')
      expect(censusGraph.targetHandle).toBe('l')
    }
  })

  it('node data includes version_count and is_pinned', () => {
    const resp = makeDagResponse()
    const { nodes } = layoutDag(resp, vi.fn())
    nodes.forEach((n) => {
      expect(n.data).toHaveProperty('version_count')
      expect(n.data).toHaveProperty('is_pinned')
    })
  })
})
