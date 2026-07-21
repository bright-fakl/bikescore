import type { EdgeProps } from 'reactflow'

// Routes source → right → around an intermediate column → target.
// When data.above is true, routes ABOVE the grid (for edges whose source is
// above y=0, e.g. census→graph). Otherwise routes BELOW all group nodes.
const BELOW_Y = 4 * 72 + 3 * 36 + 44  // GRP_H(396) + 44 = 440
const R = 8

export default function BypassEdge({
  sourceX, sourceY, targetX, targetY,
  markerEnd, style, selected, data,
}: EdgeProps) {
  const x1 = sourceX + 16  // vertical leg in gap before intermediate column
  const x2 = targetX - 16  // vertical leg in gap after intermediate column

  const above = (data as { above?: boolean } | undefined)?.above === true
  const bypassY = above
    ? Math.min(sourceY, targetY) - 40
    : BELOW_Y

  const d = above
    ? [
        `M ${sourceX} ${sourceY}`,
        `L ${x1 - R} ${sourceY}`,
        `Q ${x1} ${sourceY} ${x1} ${sourceY - R}`,
        `L ${x1} ${bypassY + R}`,
        `Q ${x1} ${bypassY} ${x1 + R} ${bypassY}`,
        `L ${x2 - R} ${bypassY}`,
        `Q ${x2} ${bypassY} ${x2} ${bypassY + R}`,
        `L ${x2} ${targetY - R}`,
        `Q ${x2} ${targetY} ${x2 + R} ${targetY}`,
        `L ${targetX} ${targetY}`,
      ].join(' ')
    : [
        `M ${sourceX} ${sourceY}`,
        `L ${x1 - R} ${sourceY}`,
        `Q ${x1} ${sourceY} ${x1} ${sourceY + R}`,
        `L ${x1} ${bypassY - R}`,
        `Q ${x1} ${bypassY} ${x1 + R} ${bypassY}`,
        `L ${x2 - R} ${bypassY}`,
        `Q ${x2} ${bypassY} ${x2} ${bypassY - R}`,
        `L ${x2} ${targetY + R}`,
        `Q ${x2} ${targetY} ${x2 + R} ${targetY}`,
        `L ${targetX} ${targetY}`,
      ].join(' ')

  return (
    <path
      d={d}
      fill="none"
      stroke={selected ? '#3b82f6' : '#b1b1b7'}
      strokeWidth={1}
      style={style}
      markerEnd={markerEnd}
      className="react-flow__edge-path"
    />
  )
}
