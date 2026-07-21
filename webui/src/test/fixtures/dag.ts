import type { DagEdge, DagNode, DagResponse } from '../../api/types'

// Current stage dependencies matching dag-layout.ts STAGE_POS
export const BASE_STAGE_DEPS: Record<string, string[]> = {
  census:       [],
  parse:        ['census'],
  destinations: ['parse'],
  jobs:         [],
  attributes:   ['parse'],
  segment:      ['attributes'],
  stress:       ['segment'],
  graph:        ['census', 'stress'],
  connectivity: ['graph'],
  scores:       ['connectivity', 'destinations', 'jobs'],
  neighborhood: ['scores'],
  export:       ['neighborhood'],
}

const STAGE_IDS = Object.keys(BASE_STAGE_DEPS)

function makeNode(id: string): DagNode {
  return {
    id,
    label: id,
    description: '',
    inputs: [],
    outputs: [],
    dependencies: BASE_STAGE_DEPS[id] ?? [],
    status: {
      name: id,
      status: 'not_started',
      hash: null,
      wall_time: null,
      metrics: {},
      error: null,
    },
    version_count: 0,
    computed_hash: null,
    is_pinned: false,
  }
}

export function makeDagResponse(): DagResponse {
  const nodes: DagNode[] = STAGE_IDS.map(makeNode)
  const edges: DagEdge[] = Object.entries(BASE_STAGE_DEPS).flatMap(([stage, deps]) =>
    deps.map((dep) => ({ source: dep, target: stage })),
  )
  return { nodes, edges }
}
