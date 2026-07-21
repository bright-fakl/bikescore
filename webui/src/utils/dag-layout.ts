import type { Edge, Node } from 'reactflow'
import type { DagNode, DagResponse } from '../api/types'

export const NODE_W = 140
export const NODE_H = 72

const STATUS_BG: Record<string, string> = {
  not_started: 'bg-gray-700 border-gray-600',
  running: 'bg-blue-700 border-blue-400 animate-pulse',
  completed: 'bg-green-700 border-green-500',
  cache_hit: 'bg-amber-600 border-amber-400',
  failed: 'bg-red-700 border-red-500',
  aborted: 'bg-orange-600 border-orange-400',
}

export function statusBgClass(status: string): string {
  return STATUS_BG[status] ?? STATUS_BG.not_started
}

// ── Layout ────────────────────────────────────────────────────────────────
//
// Four columns: Group A | Group B | Group C | export
//
//  Col 0: census + parse / destinations / jobs (census at row 0, aligns with attributes/graph)
//  Col 1: Group B — attributes / segment / stress
//  Col 2: Group C — graph / connectivity / scores / neighborhood
//  Col 3: export   (single, vertically centred)
//
//  census aligns horizontally with attributes/graph (row 0). Its edge to graph
//  columns (col 0 → col 2) so the bypass edge type fires automatically.
//
// Dataset is shown as a panel outside the DAG (not a node).
// Within-column edges use bottom/top handles (↓).
// Cross-column edges use right/left handles (→).

const COL_GAP  = 70   // horizontal gap between columns
const ROW_GAP  = 36   // vertical gap between nodes in a group

const ROW_H  = NODE_H + ROW_GAP                   // 108
const GRP_H  = 4 * NODE_H + 3 * ROW_GAP           // 396 (4-item group height)
const SINGLE_Y = (GRP_H - NODE_H) / 2             // 162 (centred beside groups)

interface Pos { col: number; y: number }

const STAGE_POS: Record<string, Pos> = {
  // Group A: data prep (col 0) — census aligns with attributes (col 1 row 0)
  census:       { col: 0, y: 0                   },
  parse:        { col: 0, y: ROW_H               },
  destinations: { col: 0, y: 2 * ROW_H           },
  jobs:         { col: 0, y: 3 * ROW_H           },
  // Group B: analysis (col 1)
  attributes:   { col: 1, y: 0                   },
  segment:      { col: 1, y: ROW_H               },
  stress:       { col: 1, y: 2 * ROW_H           },
  // Group C: scoring (col 2)
  graph:        { col: 2, y: 0                   },
  connectivity: { col: 2, y: ROW_H               },
  scores:       { col: 2, y: 2 * ROW_H           },
  neighborhood: { col: 2, y: 3 * ROW_H           },
  // Standalone
  export:       { col: 3, y: SINGLE_Y            },
}

export function layoutDag(
  resp: DagResponse,
  onNodeClick: (n: DagNode) => void,
  onVersionsClick?: (n: DagNode) => void,
): { nodes: Node[]; edges: Edge[] } {
  const stride = NODE_W + COL_GAP

  const nodes: Node[] = resp.nodes.map((n) => {
    const pos = STAGE_POS[n.id]
    return {
      id: n.id,
      type: 'stage',
      position: { x: pos ? pos.col * stride : 9 * stride, y: pos ? pos.y : 0 },
      data: {
        label: n.label ?? n.id,
        info: n.status,
        version_count: n.version_count,
        computed_hash: n.computed_hash,
        is_pinned: n.is_pinned,
        config_mismatch: n.config_mismatch ?? false,
        onClick: () => onNodeClick(n),
        onVersionsClick: onVersionsClick ? () => onVersionsClick(n) : undefined,
      },
    }
  })

  const edges: Edge[] = resp.edges.map((e) => {
    const sp = STAGE_POS[e.source]
    const tp = STAGE_POS[e.target]
    const sameCol = sp && tp && sp.col === tp.col

    const colDist = sp && tp ? Math.abs(tp.col - sp.col) : 0
    const bypass  = !sameCol && colDist >= 2

    const above = bypass && sp !== undefined && tp !== undefined && sp.y <= tp.y
    return {
      id: `${e.source}->${e.target}`,
      source: e.source,
      target: e.target,
      sourceHandle: sameCol ? 'b' : 'r',
      targetHandle: sameCol ? 't' : 'l',
      type: bypass ? 'bypass' : 'smoothstep',
      data: above ? { above: true } : undefined,
      animated: false,
    }
  })

  return { nodes, edges }
}
