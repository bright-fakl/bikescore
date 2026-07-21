import { useEffect, useState } from 'react'
import StageAttributesList from './StageAttributesList'
import { useNavigate } from 'react-router-dom'
import { fetchStageVersions, fetchRunStages, fetchStageRuns, runValidation } from '../api/client'
import type { ComputedStage, DagNode, RunManifest, StageVersionsResponse, ValidationReport } from '../api/types'

interface Props {
  node: DagNode
  slug: string
  runId?: string
  manifest?: RunManifest | null
  onClose: () => void
  onNavigate?: (stageId: string) => void
  onForceRerun?: (stageName: string) => void
}

function copyToClipboard(text: string) {
  navigator.clipboard.writeText(text).catch(() => {})
}

function KV({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-2 py-0.5">
      <span className="text-gray-500 text-xs shrink-0">{label}</span>
      <span className="text-gray-300 text-xs text-right break-all">{children}</span>
    </div>
  )
}

// Stages whose detail panel shows an Attributes tab. Since Phase 34i all way
// attributes run in the single Attributes stage (the per-stage "gate" concept is
// gone), so only that stage lists them.
const STAGES_WITH_ATTRIBUTES = new Set<string>(['attributes'])

type Section = 'identity' | 'versions' | 'params' | 'attributes'
const TAB_LABELS: Record<Section, string> = {
  identity: 'Identity',
  versions: 'Shared by',
  params: 'Params',
  attributes: 'Attributes',
}

export default function StageDetailPanel({ node, slug, runId, manifest, onClose, onNavigate, onForceRerun }: Props) {
  const navigate = useNavigate()
  const [versions, setVersions] = useState<StageVersionsResponse | null>(null)
  const [versionsLoading, setVersionsLoading] = useState(false)
  const [computedStage, setComputedStage] = useState<ComputedStage | null>(null)
  const [provenance, setProvenance] = useState<{ run_id: string; name: string; status: string; created_at: string }[] | null>(null)
  const [provenanceLoading, setProvenanceLoading] = useState(false)
  const [validating, setValidating] = useState(false)
  const [validateResult, setValidateResult] = useState<ValidationReport | null>(null)
  const [validateError, setValidateError] = useState<string | null>(null)
  const [activeSection, setActiveSection] = useState<Section>('identity')

  useEffect(() => {
    setVersions(null)
    setValidateResult(null)
    setValidateError(null)
    setComputedStage(null)
    setProvenance(null)
    setActiveSection('identity')
    if (!node) return

    setVersionsLoading(true)
    fetchStageVersions(slug, node.id)
      .then(setVersions)
      .catch(() => {})
      .finally(() => setVersionsLoading(false))

    if (runId) {
      fetchRunStages(slug, runId)
        .then(stages => {
          const cs = stages.find(s => s.stage_name === node.id) ?? null
          setComputedStage(cs)
        })
        .catch(() => {})
    }
  }, [node?.id, slug, runId])

  useEffect(() => {
    if (activeSection !== 'versions') return
    const hash = manifest?.stage_hashes[node.id] ?? node.computed_hash
    if (!hash || provenance !== null) return
    setProvenanceLoading(true)
    fetchStageRuns(slug, hash)
      .then(setProvenance)
      .catch(() => setProvenance([]))
      .finally(() => setProvenanceLoading(false))
  }, [activeSection, node?.id])

  async function handleValidate() {
    setValidating(true)
    setValidateError(null)
    setValidateResult(null)
    try {
      const r = await runValidation(slug, node.id)
      setValidateResult(r)
    } catch (e) {
      setValidateError(String(e))
    } finally {
      setValidating(false)
    }
  }

  const hash = manifest?.stage_hashes[node.id] ?? node.computed_hash
  const isComputed = manifest ? manifest.computed_in_this_run.includes(node.id) : false
  const isReused = manifest ? (node.id in manifest.stage_hashes && !isComputed) : false
  const stateLabel = !manifest ? (node.status.status)
    : isComputed ? 'computed'
    : isReused ? 'reused'
    : 'missing'

  const paramSnapshot = computedStage?.param_snapshot ?? {}
  const outputSummary = computedStage?.output_summary ?? {}

  return (
    <div className="w-80 border-l border-gray-800 bg-gray-900/90 flex flex-col flex-shrink-0 overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-800">
        <div className="font-semibold text-white">{node.label || node.id}</div>
        <button onClick={onClose} className="text-gray-500 hover:text-white">✕</button>
      </div>

      {/* Section tabs */}
      <div className="flex border-b border-gray-800">
        {(['identity', 'versions', 'params', ...(STAGES_WITH_ATTRIBUTES.has(node.id) ? ['attributes' as Section] : [])] as Section[]).map(s => (
          <button
            key={s}
            onClick={() => setActiveSection(s)}
            className={`flex-1 text-xs py-2 ${
              activeSection === s
                ? 'text-white border-b-2 border-blue-500'
                : 'text-gray-500 hover:text-gray-300'
            }`}
          >
            {TAB_LABELS[s]}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {activeSection === 'identity' && (
          <>
            <div className="space-y-1">
              <KV label="stage">{node.id}</KV>
              <KV label="state">
                <span className={
                  stateLabel === 'computed' ? 'text-green-400'
                  : stateLabel === 'reused' ? 'text-amber-400'
                  : stateLabel === 'missing' ? 'text-red-400'
                  : 'text-gray-400'
                }>{stateLabel}</span>
              </KV>
              {hash && (
                <div className="flex justify-between gap-2 py-0.5">
                  <span className="text-gray-500 text-xs shrink-0">hash</span>
                  <span className="text-gray-300 text-xs font-mono flex items-center gap-1">
                    {hash.slice(0, 12)}…
                    <button
                      onClick={() => copyToClipboard(hash)}
                      className="text-gray-600 hover:text-gray-400 text-[10px]"
                      title="Copy full hash"
                    >⎘</button>
                  </span>
                </div>
              )}
              {node.description && (
                <div className="mt-2 text-xs text-gray-500 italic">{node.description}</div>
              )}
            </div>

            {/* Inputs */}
            {node.dependencies.length > 0 && (
              <div>
                <div className="text-xs text-gray-500 uppercase font-semibold mb-1">Inputs</div>
                <div className="flex flex-wrap gap-1">
                  {node.dependencies.map(dep => (
                    onNavigate ? (
                      <button
                        key={dep}
                        onClick={() => onNavigate(dep)}
                        className="text-xs bg-gray-800 text-blue-300 hover:bg-gray-700 px-2 py-0.5 rounded font-mono"
                      >
                        {dep}
                      </button>
                    ) : (
                      <span key={dep} className="text-xs bg-gray-800 text-gray-300 px-2 py-0.5 rounded font-mono">
                        {dep}
                      </span>
                    )
                  ))}
                </div>
              </div>
            )}

            {/* Validate */}
            <div>
              <div className="text-xs text-gray-500 uppercase font-semibold mb-2">Validation</div>
              <button
                onClick={handleValidate}
                disabled={validating}
                className="px-3 py-1.5 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded w-full disabled:opacity-50"
              >
                {validating ? 'Running…' : 'Run validation'}
              </button>
              {validateError && (
                <div className="mt-2 text-xs text-red-400">
                  {validateError.includes('404') || validateError.includes('no reference')
                    ? 'No reference data available.'
                    : validateError}
                </div>
              )}
              {validateResult && (
                <div className={`mt-2 rounded p-2 text-xs ${validateResult.passed ? 'bg-green-900/20 text-green-300' : 'bg-red-900/20 text-red-300'}`}>
                  {validateResult.passed ? '✓ Passed' : `✗ ${validateResult.rows_differing} rows differ`}
                  {' '}· {validateResult.rows_total} total
                </div>
              )}
            </div>

            {/* Force rerun */}
            <div>
              <button
                onClick={() => onForceRerun?.(node.id)}
                disabled={!onForceRerun}
                className="w-full px-3 py-1.5 text-xs text-orange-400 border border-orange-800 hover:border-orange-600 hover:bg-orange-900/20 rounded disabled:opacity-40"
              >
                Force rerun from here ↗
              </button>
            </div>
          </>
        )}

        {activeSection === 'versions' && (
          <>
            {versionsLoading && <div className="text-gray-500 text-xs">Loading…</div>}
            {versions && versions.versions.length === 0 && (
              <div className="text-gray-600 text-xs">Not shared with other runs.</div>
            )}
            {versions && versions.versions.map(v => (
              <div key={v.hash} className={`rounded p-2 text-xs border ${v.is_current ? 'border-blue-700 bg-blue-900/20' : 'border-gray-800'}`}>
                <div className="flex items-center justify-between mb-1">
                  <span className="font-mono text-gray-300">{v.hash.slice(0, 12)}…</span>
                  <button
                    onClick={() => copyToClipboard(v.hash)}
                    className="text-gray-600 hover:text-gray-400 text-[10px]"
                  >⎘</button>
                </div>
                <div className="text-gray-500">{new Date(v.created_at).toLocaleString()}</div>
                {v.wall_time && <div className="text-gray-600">{v.wall_time.toFixed(1)}s</div>}
                <div className="text-gray-600">{v.size_mb.toFixed(1)} MB</div>
                {v.is_current && <div className="text-blue-400 mt-0.5">● current</div>}
              </div>
            ))}

            {/* Provenance */}
            {hash && (
              <div>
                <div className="text-xs text-gray-500 uppercase font-semibold mb-2 mt-2">Provenance</div>
                {provenanceLoading && <div className="text-gray-600 text-xs">Loading…</div>}
                {provenance && provenance.length === 0 && (
                  <div className="text-gray-600 text-xs">No other runs used this hash.</div>
                )}
                {provenance && provenance.map(p => (
                  <button
                    key={p.run_id}
                    onClick={() => navigate(`/${slug}/runs/${p.run_id}`)}
                    className="w-full text-left px-2 py-1 rounded hover:bg-gray-800 text-xs mb-0.5"
                  >
                    <span className="text-gray-300">{p.name || p.run_id.slice(0, 8)}</span>
                    <span className={`ml-2 text-[10px] ${
                      p.status === 'completed' ? 'text-green-500'
                      : p.status === 'failed' ? 'text-red-500'
                      : 'text-gray-500'
                    }`}>{p.status}</span>
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        {activeSection === 'params' && (
          <>
            {Object.keys(paramSnapshot).length > 0 ? (
              <div>
                <div className="text-xs text-gray-500 uppercase font-semibold mb-1">Parameters</div>
                {Object.entries(paramSnapshot).map(([k, v]) => (
                  <KV key={k} label={k}>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</KV>
                ))}
              </div>
            ) : (
              <div className="text-gray-600 text-xs">No parameter snapshot available.</div>
            )}

            {Object.keys(outputSummary).length > 0 && (
              <div>
                <div className="text-xs text-gray-500 uppercase font-semibold mb-1 mt-3">Output summary</div>
                {Object.entries(outputSummary).map(([k, v]) => (
                  <KV key={k} label={k}>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</KV>
                ))}
              </div>
            )}
          </>
        )}

        {activeSection === 'attributes' && STAGES_WITH_ATTRIBUTES.has(node.id) && (
          <StageAttributesList slug={slug} />
        )}
      </div>
    </div>
  )
}
