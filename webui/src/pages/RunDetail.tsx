import { useEffect, useRef, useState } from 'react'
import { useParams, Link, useNavigate, useLocation } from 'react-router-dom'
import ReactFlow, { Background, Controls, ReactFlowProvider } from 'reactflow'
import 'reactflow/dist/style.css'
import Map, { Source, Layer, Popup } from 'react-map-gl/maplibre'
import type { MapRef, LngLatBoundsLike, MapLayerMouseEvent } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'

import { renameRun, fetchDataset, fetchCityRuns } from '../api/client'
import {
  fetchRunManifest, fetchRunLog,
  stopRun, protectRun, unprotectRun, deleteRun,
  fetchDag,
} from '../api/client'
import type { RunManifest, DatasetResponse, RunSummary } from '../api/types'
import { useRunStore } from '../stores/runStore'
import LogViewer from '../components/LogViewer'
import StageDetailPanel from '../components/StageDetailPanel'
import StageNode from '../components/StageNode'
import BypassEdge from '../components/BypassEdge'
import LayerSwitcher from '../components/LayerSwitcher'
import NewRunModal from '../components/NewRunModal'
import { layoutDag } from '../utils/dag-layout'
import ExportPanel from '../components/ExportPanel'
import type { DagNode, DagResponse } from '../api/types'

const NODE_TYPES = { stage: StageNode }
const EDGE_TYPES = { bypass: BypassEdge }

const BASE = import.meta.env.VITE_API_BASE ?? ''

// ── Stress colour scale ───────────────────────────────────────────────────────

const STRESS_PALETTE: Record<number, string> = {
  1: '#22c55e',
  2: '#facc15',
  3: '#f97316',
  4: '#ef4444',
}


// ── Stress / score column selectors ──────────────────────────────────────────

type StressColumn = 'ft_seg_stress' | 'tf_seg_stress' | 'ft_int_stress' | 'tf_int_stress' | 'ft_stress' | 'tf_stress'
const STRESS_COLUMN_OPTIONS: { value: StressColumn; label: string }[] = [
  { value: 'ft_seg_stress',  label: 'FT segment stress'      },
  { value: 'tf_seg_stress',  label: 'TF segment stress'      },
  { value: 'ft_int_stress',  label: 'FT intersection stress' },
  { value: 'tf_int_stress',  label: 'TF intersection stress' },
  { value: 'ft_stress',      label: 'FT overall stress'      },
  { value: 'tf_stress',      label: 'TF overall stress'      },
]

type ScoreColumn = 'overall_score' | 'people_score' | 'opportunity_score' | 'core_services_score' | 'recreation_score' | 'transit_score' | 'retail_score'
const SCORE_COLUMN_OPTIONS: { value: ScoreColumn; label: string }[] = [
  { value: 'overall_score',       label: 'Overall score'       },
  { value: 'people_score',        label: 'People score'        },
  { value: 'opportunity_score',   label: 'Opportunity score'   },
  { value: 'core_services_score', label: 'Core services score' },
  { value: 'recreation_score',    label: 'Recreation score'    },
  { value: 'transit_score',       label: 'Transit score'       },
  { value: 'retail_score',        label: 'Retail score'        },
]

// ── Destination colours ───────────────────────────────────────────────────────

const KNOWN_DEST_STEMS = [
  'parks', 'hospitals', 'schools', 'colleges',
  'supermarkets', 'libraries', 'transit',
]

const DEST_COLORS: Record<string, string> = {
  parks:        '#4ade80',
  hospitals:    '#f87171',
  schools:      '#60a5fa',
  colleges:     '#818cf8',
  supermarkets: '#fbbf24',
  libraries:    '#a78bfa',
  transit:      '#34d399',
}

// ── Layer initial config ──────────────────────────────────────────────────────

type LayerCfg = { group: string; label: string; file: string; visible: boolean; opacity: number }

const LAYER_INIT: Record<string, LayerCfg> = {
  boundary:      { group: 'Base',         label: 'Boundary',      file: 'boundary',       visible: true,  opacity: 1   },
  census_blocks: { group: 'Scores',       label: 'Census Blocks', file: 'census_blocks',  visible: true,  opacity: 0.6 },
  ways:          { group: 'Stress',       label: 'Road Segments', file: 'ways',           visible: true,  opacity: 0.9 },
  intersections: { group: 'Stress',       label: 'Intersections', file: 'intersections',  visible: false, opacity: 0.8 },
  destinations:  { group: 'Destinations', label: 'Destinations',  file: '__destinations__', visible: false, opacity: 0.8 },
}

// ── Stage state helpers ───────────────────────────────────────────────────────

type RunNodeState = 'computed' | 'reused' | 'skipped' | 'missing'

function stateForStage(
  stageName: string,
  manifest: RunManifest,
): RunNodeState {
  const inHashes = stageName in manifest.stage_hashes
  if (!inHashes) {
    const intent = manifest.intent
    if (intent?.from_stage || intent?.until_stage) return 'skipped'
    return 'missing'
  }
  return manifest.computed_in_this_run.includes(stageName) ? 'computed' : 'reused'
}

// ── GeoJSON helpers ───────────────────────────────────────────────────────────

function geojsonBbox(data: unknown): LngLatBoundsLike | null {
  try {
    const features = (data as { features?: { geometry?: { coordinates?: unknown } }[] }).features
    if (!features?.length) return null
    let minLng = Infinity, minLat = Infinity, maxLng = -Infinity, maxLat = -Infinity
    function walkCoords(coords: unknown) {
      if (Array.isArray(coords) && typeof coords[0] === 'number') {
        const [lng, lat] = coords as number[]
        if (lng < minLng) minLng = lng
        if (lng > maxLng) maxLng = lng
        if (lat < minLat) minLat = lat
        if (lat > maxLat) maxLat = lat
      } else if (Array.isArray(coords)) {
        coords.forEach(walkCoords)
      }
    }
    features.forEach(f => walkCoords(f?.geometry?.coordinates))
    if (!isFinite(minLng)) return null
    return [[minLng, minLat], [maxLng, maxLat]]
  } catch {
    return null
  }
}

/** Collect the distinct non-null values for a property across all features. */
function distinctPropValues(data: unknown, prop: string): number[] {
  try {
    const features = (data as { features?: { properties?: Record<string, unknown> }[] }).features ?? []
    const seen = new Set<number>()
    for (const f of features) {
      const v = f?.properties?.[prop]
      if (v != null && typeof v === 'number') seen.add(v)
    }
    return [...seen].sort((a, b) => a - b)
  } catch {
    return []
  }
}

// ── Status badge ──────────────────────────────────────────────────────────────

type Tab = 'stages' | 'map' | 'log' | 'export'

function statusBadge(status: string) {
  const colours: Record<string, string> = {
    completed: 'bg-green-800 text-green-200',
    running:   'bg-blue-800 text-blue-200 animate-pulse',
    failed:    'bg-red-800 text-red-200',
    complete:  'bg-green-800 text-green-200',
  }
  return (
    <span className={`text-xs px-2 py-0.5 rounded font-mono ${colours[status] ?? 'bg-gray-700 text-gray-300'}`}>
      {status}
    </span>
  )
}

// ── Popup content ─────────────────────────────────────────────────────────────

interface PopupInfo {
  lng: number
  lat: number
  properties: Record<string, unknown>
  layerType: string
}

function PopupContent({ info }: { info: PopupInfo }) {
  const { properties, layerType } = info
  const SKIP = new Set(['geometry', 'geom', 'geoid20'])

  const entries = Object.entries(properties)
    .filter(([k, v]) => !SKIP.has(k) && v != null && v !== '')
    .slice(0, 12)

  const title: Record<string, string> = {
    ways: 'Road Segment',
    census_blocks: 'Census Block',
    intersections: 'Intersection',
    destinations: 'Destination',
  }

  return (
    <div className="bg-gray-900 border border-gray-700 rounded p-3 text-xs min-w-[180px] max-w-[260px] shadow-lg">
      <div className="font-semibold text-gray-200 mb-2">{title[layerType] ?? layerType}</div>
      <div className="space-y-0.5">
        {entries.map(([k, v]) => (
          <div key={k} className="flex gap-2 justify-between">
            <span className="text-gray-500 shrink-0">{k}</span>
            <span className="text-gray-300 text-right break-all font-mono">{String(v)}</span>
          </div>
        ))}
        {entries.length === 0 && <div className="text-gray-600">No properties</div>}
      </div>
    </div>
  )
}

// ── Map layers ────────────────────────────────────────────────────────────────

function MapLayers({
  layers,
  geojson,
  destGeojson,
  destOpacity,
  stressColumn,
  censusScoreColumn,
}: {
  layers: Record<string, LayerCfg>
  geojson: Record<string, unknown | null>
  destGeojson: (unknown | null)[]
  destOpacity: number
  stressColumn: StressColumn
  censusScoreColumn: ScoreColumn
}) {
  return (
    <>
      {/* Boundary — solid outline */}
      {layers.boundary?.visible && geojson['boundary'] && (
        <Source id="boundary" type="geojson" data={geojson['boundary'] as never}>
          <Layer
            id="boundary-line"
            type="line"
            paint={{
              'line-color': '#94a3b8',
              'line-width': 2,
              'line-opacity': layers.boundary.opacity,
            }}
          />
        </Source>
      )}

      {/* Census blocks — filled by overall_score */}
      {layers.census_blocks?.visible && geojson['census_blocks'] && (
        <Source id="census_blocks" type="geojson" data={geojson['census_blocks'] as never}>
          <Layer
            id="census_blocks-fill"
            type="fill"
            paint={{
              'fill-color': [
                'interpolate', ['linear'],
                ['coalesce', ['get', censusScoreColumn], 0],
                0,   '#1e3a5f',
                25,  '#1d4ed8',
                50,  '#0891b2',
                75,  '#22d3ee',
                100, '#6ee7b7',
              ] as never,
              'fill-opacity': layers.census_blocks.opacity,
            }}
          />
          <Layer
            id="census_blocks-outline"
            type="line"
            paint={{
              'line-color': '#475569',
              'line-width': 0.5,
              'line-opacity': layers.census_blocks.opacity,
            }}
          />
        </Source>
      )}

      {/* Ways — colored by ft_stress */}
      {layers.ways?.visible && geojson['ways'] && (
        <Source id="ways" type="geojson" data={geojson['ways'] as never}>
          <Layer
            id="ways-line"
            type="line"
            paint={{
              'line-color': [
                'match', ['coalesce', ['get', stressColumn], 0],
                1, STRESS_PALETTE[1],
                2, STRESS_PALETTE[2],
                3, STRESS_PALETTE[3],
                4, STRESS_PALETTE[4],
                '#6b7280',
              ] as never,
              'line-width': [
                'interpolate', ['linear'], ['zoom'],
                10, 1,
                15, 3,
              ] as never,
              'line-opacity': layers.ways.opacity,
            }}
          />
        </Source>
      )}

      {/* Intersections — circle points */}
      {layers.intersections?.visible && geojson['intersections'] && (
        <Source id="intersections" type="geojson" data={geojson['intersections'] as never}>
          <Layer
            id="intersections-circle"
            type="circle"
            paint={{
              'circle-radius': [
                'interpolate', ['linear'], ['zoom'],
                10, 2,
                15, 5,
              ] as never,
              'circle-color': [
                'case',
                ['==', ['get', 'signalized'], true], '#f59e0b',
                '#94a3b8',
              ] as never,
              'circle-opacity': layers.intersections.opacity,
              'circle-stroke-width': 1,
              'circle-stroke-color': '#1f2937',
            }}
          />
        </Source>
      )}

      {/* Destinations — one circle layer per dest type */}
      {layers.destinations?.visible && KNOWN_DEST_STEMS.map((stem, i) => {
        const data = destGeojson[i]
        if (!data) return null
        const color = DEST_COLORS[stem] ?? '#f472b6'
        return (
          <Source key={`dest-${stem}`} id={`dest-${stem}`} type="geojson" data={data as never}>
            <Layer
              id={`dest-${stem}-circle`}
              type="circle"
              paint={{
                'circle-radius': 5,
                'circle-color': color,
                'circle-opacity': destOpacity,
                'circle-stroke-width': 1,
                'circle-stroke-color': '#1f2937',
              }}
            />
          </Source>
        )
      })}
    </>
  )
}

// ── Map legend ────────────────────────────────────────────────────────────────

function MapLegend({
  layers,
  waysData,
  destGeojson,
  stressColumn,
  censusScoreColumn,
}: {
  layers: Record<string, LayerCfg>
  waysData: unknown | null
  destGeojson: (unknown | null)[]
  stressColumn: StressColumn
  censusScoreColumn: ScoreColumn
}) {
  const stressLevels = layers.ways?.visible && waysData
    ? distinctPropValues(waysData, stressColumn)
    : []
  const activeDests = layers.destinations?.visible
    ? KNOWN_DEST_STEMS.filter((_, i) => destGeojson[i] != null)
    : []

  const hasContent = stressLevels.length > 0
    || layers.census_blocks?.visible
    || layers.intersections?.visible
    || activeDests.length > 0

  if (!hasContent) return null

  return (
    <div className="absolute bottom-4 left-4 bg-gray-900/90 border border-gray-700 rounded p-3 text-xs space-y-3 pointer-events-none">
      {stressLevels.length > 0 && (
        <div>
          <div className="text-gray-400 uppercase font-bold mb-1">Stress level</div>
          <div className="text-gray-500 text-[10px] mb-1">{STRESS_COLUMN_OPTIONS.find(o => o.value === stressColumn)?.label ?? stressColumn}</div>
          {stressLevels.map(lvl => (
            <div key={lvl} className="flex items-center gap-2 mb-0.5">
              <span className="w-8 h-2 rounded inline-block" style={{ backgroundColor: STRESS_PALETTE[lvl] ?? '#6b7280' }} />
              <span className="text-gray-300">{lvl}</span>
            </div>
          ))}
          <div className="flex items-center gap-2">
            <span className="w-8 h-2 rounded inline-block bg-gray-500" />
            <span className="text-gray-300">None</span>
          </div>
        </div>
      )}
      {layers.census_blocks?.visible && (
        <div>
          <div className="text-gray-400 uppercase font-bold mb-1">Block score</div>
          <div className="text-gray-500 text-[10px] mb-1">{SCORE_COLUMN_OPTIONS.find(o => o.value === censusScoreColumn)?.label ?? censusScoreColumn}</div>
          <div className="flex items-center gap-1">
            <span className="text-gray-400 text-[10px] w-4">0</span>
            <div className="w-20 h-3 rounded" style={{
              background: 'linear-gradient(to right, #1e3a5f, #1d4ed8, #0891b2, #22d3ee, #6ee7b7)',
            }} />
            <span className="text-gray-400 text-[10px] w-6">100</span>
          </div>
        </div>
      )}
      {layers.intersections?.visible && (
        <div>
          <div className="text-gray-400 uppercase font-bold mb-1">Intersections</div>
          <div className="flex items-center gap-2 mb-0.5">
            <span className="w-3 h-3 rounded-full inline-block" style={{ backgroundColor: '#f59e0b' }} />
            <span className="text-gray-300">Signalized</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full inline-block bg-slate-400" />
            <span className="text-gray-300">Unsignalized</span>
          </div>
        </div>
      )}
      {activeDests.length > 0 && (
        <div>
          <div className="text-gray-400 uppercase font-bold mb-1">Destinations</div>
          {activeDests.map(stem => (
            <div key={stem} className="flex items-center gap-2 mb-0.5">
              <span className="w-3 h-3 rounded-full inline-block" style={{ backgroundColor: DEST_COLORS[stem] }} />
              <span className="text-gray-300 capitalize">{stem}</span>
            </div>
          ))}
        </div>
      )}

    </div>
  )
}

// ── Main component ────────────────────────────────────────────────────────────

export default function RunDetail() {
  const { slug, runId } = useParams<{ slug: string; runId: string }>()
  const navigate = useNavigate()
  const location = useLocation()
  const [manifest, setManifest] = useState<RunManifest | null>(null)
  const [dag, setDag] = useState<DagResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>(() => location.hash === '#export' ? 'export' : 'stages')
  const [selectedNode, setSelectedNode] = useState<DagNode | null>(null)
  const logCursorRef = useRef(0)
  const [layers, setLayers] = useState(LAYER_INIT)
  const [geojson, setGeojson] = useState<Record<string, unknown | null>>({})
  const [destGeojson, setDestGeojson] = useState<(unknown | null)[]>([])
  const [dataset, setDataset] = useState<DatasetResponse | null>(null)
  const [popup, setPopup] = useState<PopupInfo | null>(null)
  const [mapLoaded, setMapLoaded] = useState(false)
  const mapRef = useRef<MapRef>(null)
  const boundsApplied = useRef(false)
  const { logs, appendLog, clearRun } = useRunStore()
  const [editName, setEditName] = useState<string | null>(null)
  const [showNewRun, setShowNewRun] = useState(false)
  const [forceFromStage, setForceFromStage] = useState<string | undefined>()
  const [stressColumn, setStressColumn] = useState<StressColumn>('ft_seg_stress')
  const [censusScoreColumn, setCensusScoreColumn] = useState<ScoreColumn>('overall_score')
  const [showComparePicker, setShowComparePicker] = useState(false)
  const [cityRuns, setCityRuns] = useState<RunSummary[]>([])

  async function load() {
    if (!runId || !slug) return
    clearRun()
    setLoading(true)
    try {
      const [m, d] = await Promise.all([
        fetchRunManifest(slug, runId),
        fetchDag(slug),
      ])
      setManifest(m)
      setDag(d)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [runId, slug])

  // Poll for run progress + live logs while the run is still in flight
  useEffect(() => {
    if (!slug || !runId || manifest?.status !== 'running') return
    logCursorRef.current = 0
    clearRun()
    const timer = setInterval(async () => {
      try {
        const [m, { lines }] = await Promise.all([
          fetchRunManifest(slug!, runId!),
          fetchRunLog(slug!, runId!),
        ])
        setManifest(m)
        const newLines = lines.slice(logCursorRef.current)
        newLines.forEach(l => appendLog(l.level, l.msg, l.stage ?? undefined))
        logCursorRef.current = lines.length
      } catch { /* ignore transient errors */ }
    }, 2000)
    return () => clearInterval(timer)
  }, [slug, runId, manifest?.status])

  // Fetch dataset whenever manifest.dataset_id changes (initial load or after run_complete)
  useEffect(() => {
    const dsId = manifest?.dataset_id
    if (!dsId) { setDataset(null); return }
    fetchDataset(dsId, slug!).then(setDataset).catch(() => setDataset(null))
  }, [manifest?.dataset_id])

  // Load log for completed run on Log tab open or run change
  useEffect(() => {
    if (tab === 'log' && manifest?.status !== 'running' && runId) {
      fetchRunLog(slug!, runId).then(({ lines }) => {
        clearRun()
        logCursorRef.current = lines.length
        lines.forEach(l => appendLog(l.level, l.msg, l.stage ?? undefined))
      }).catch(() => {})
    }
  }, [tab, runId])

  // Load map layers lazily when tab or layer visibility changes
  useEffect(() => {
    if (tab !== 'map' || !slug || !manifest) return
    const visibleFiles = Object.values(layers)
      .filter(l => l.visible && l.file !== '__destinations__')
      .map(l => l.file)
    visibleFiles.forEach(layer => {
      if (geojson[layer] !== undefined || !runId) return
      const url = `${BASE}/api/cities/${slug}/runs/${runId}/geojson/${layer}`
      fetch(url)
        .then(r => r.ok ? r.json() : null)
        .then(data => setGeojson(prev => ({ ...prev, [layer]: data })))
        .catch(() => setGeojson(prev => ({ ...prev, [layer]: null })))
    })
  }, [tab, layers])

  // Fit map to boundary once both map is loaded and boundary data is ready
  useEffect(() => {
    if (!mapLoaded || boundsApplied.current) return
    const data = geojson['boundary']
    if (!data) return
    const bbox = geojsonBbox(data)
    if (bbox) {
      mapRef.current?.fitBounds(bbox, { padding: 60, duration: 800 })
      boundsApplied.current = true
    }
  }, [mapLoaded, geojson])

  // Load destinations when layer becomes visible: one run-scoped endpoint
  // returns a single FeatureCollection tagged by `dest_type`; split it into the
  // per-stem array the map/legend already consume.
  useEffect(() => {
    if (!layers.destinations?.visible || !slug || !runId || destGeojson.length > 0) return
    fetch(`${BASE}/api/cities/${slug}/runs/${runId}/geojson/destinations`)
      .then(r => r.ok ? r.json() : null)
      .then((fc: { features?: { properties?: { dest_type?: string } }[] } | null) => {
        if (!fc?.features) { setDestGeojson(KNOWN_DEST_STEMS.map(() => null)); return }
        setDestGeojson(KNOWN_DEST_STEMS.map(stem => {
          const features = fc.features!.filter(f => f.properties?.dest_type === stem)
          return features.length ? { type: 'FeatureCollection', features } : null
        }))
      })
      .catch(() => setDestGeojson(KNOWN_DEST_STEMS.map(() => null)))
  }, [layers.destinations?.visible, slug])

  function resetMapView() {
    const data = geojson['boundary']
    if (!data || !mapRef.current) return
    const bbox = geojsonBbox(data)
    if (bbox) mapRef.current.fitBounds(bbox, { padding: 60, duration: 600 })
  }

  function handleMapClick(e: MapLayerMouseEvent) {
    setPopup(null)
    const feature = e.features?.[0]
    if (!feature) return
    const layerId = feature.layer?.id ?? ''
    let layerType = 'unknown'
    if (layerId.startsWith('ways')) layerType = 'ways'
    else if (layerId.startsWith('census')) layerType = 'census_blocks'
    else if (layerId.startsWith('intersections')) layerType = 'intersections'
    else if (layerId.startsWith('dest-')) layerType = 'destinations'
    const props = (feature.properties ?? {}) as Record<string, unknown>
    setPopup({ lng: e.lngLat.lng, lat: e.lngLat.lat, properties: props, layerType })
  }

  // Interactive layer IDs for click events
  const interactiveLayerIds = [
    layers.ways?.visible ? 'ways-line' : null,
    layers.census_blocks?.visible ? 'census_blocks-fill' : null,
    layers.intersections?.visible ? 'intersections-circle' : null,
    ...(layers.destinations?.visible
      ? KNOWN_DEST_STEMS.filter((_, i) => destGeojson[i] != null).map(s => `dest-${s}-circle`)
      : []),
  ].filter(Boolean) as string[]

  // Build DAG nodes with run state overlaid
  const { nodes: rfNodes, edges: rfEdges } = dag
    ? (() => {
        const augmented: DagResponse = {
          edges: dag.edges,
          nodes: dag.nodes.map(n => {
            if (!manifest) return n
            const state = stateForStage(n.id, manifest)
            const hash = manifest.stage_hashes[n.id] ?? null
            return {
              ...n,
              computed_hash: hash,
              status: {
                ...n.status,
                status: state === 'computed' ? 'completed'
                      : state === 'reused'   ? 'cache_hit'
                      : 'not_started',
                hash,
              },
            }
          }),
        }
        return layoutDag(augmented, n => setSelectedNode(n))
      })()
    : { nodes: [], edges: [] }

  function handleForceRerun(stageName: string) {
    setForceFromStage(stageName)
    setShowNewRun(true)
  }

  async function handleStop() {
    if (!runId) return
    try { await stopRun(slug!, runId) } catch { /* ignore */ }
  }

  async function handleProtect() {
    if (!manifest || !runId) return
    try {
      if (manifest.protected) await unprotectRun(slug!, runId)
      else await protectRun(slug!, runId)
      setManifest({ ...manifest, protected: !manifest.protected })
    } catch { /* ignore */ }
  }

  async function handleDelete() {
    if (!runId || !slug) return
    if (!confirm('Delete this run? This cannot be undone.')) return
    try {
      await deleteRun(slug, runId)
      navigate(`/${slug}`)
    } catch (e) {
      alert(String(e))
    }
  }

  async function handleRename(newName: string) {
    if (!runId || !manifest || newName === manifest.name) { setEditName(null); return }
    try {
      await renameRun(slug!, runId, newName)
      setManifest({ ...manifest, name: newName })
    } catch { /* ignore */ }
    setEditName(null)
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-gray-500">Loading run…</div>
      </div>
    )
  }

  if (error || !manifest) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="text-red-400">{error ?? 'Run not found'}</div>
      </div>
    )
  }

  const runLabel = manifest.name || manifest.run_id.slice(0, 8)
  const cityLabel = slug ?? ''
  const computedCount = manifest.computed_in_this_run.length
  const reusedCount = Object.keys(manifest.stage_hashes).length - computedCount
  const datasetLabel = dataset?.name || (manifest.dataset_id ? manifest.dataset_id.slice(0, 12) : null)

  return (
    <div className="h-screen bg-gray-950 text-gray-200 flex flex-col">
      {/* Header */}
      <div className="border-b border-gray-800 bg-gray-900/50 flex-shrink-0">
        <div className="max-w-7xl mx-auto px-6 py-3">
          <div className="text-xs text-gray-500 mb-1">
            <Link to="/" className="hover:text-gray-300">Project</Link>
            <span className="mx-1.5">›</span>
            <Link to={`/${cityLabel}`} className="hover:text-gray-300">{cityLabel}</Link>
            <span className="mx-1.5">›</span>
            <span className="text-gray-300">{runLabel}</span>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {editName !== null ? (
              <input
                autoFocus
                className="text-lg font-bold bg-transparent border-b border-blue-500 text-white outline-none w-64"
                value={editName}
                onChange={e => setEditName(e.target.value)}
                onBlur={e => handleRename(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') handleRename(editName)
                  if (e.key === 'Escape') setEditName(null)
                }}
              />
            ) : (
              <h1
                className="text-lg font-bold text-white cursor-text hover:underline decoration-dotted"
                onClick={() => setEditName(manifest.name || manifest.run_id.slice(0, 8))}
                title="Click to rename"
              >
                {runLabel}
              </h1>
            )}
            {statusBadge(manifest.status)}
            {manifest.protected && (
              <span className="text-xs bg-purple-900 text-purple-200 px-2 py-0.5 rounded">protected</span>
            )}
            {manifest.pipeline_version && (
              <span className="text-xs bg-gray-800 text-gray-400 px-2 py-0.5 rounded font-mono">
                v{manifest.pipeline_version}
              </span>
            )}
            {datasetLabel && (
              <button
                onClick={() => navigate(`/${slug}/datasets`)}
                className="text-xs bg-gray-800 text-gray-300 hover:bg-gray-700 px-2 py-0.5 rounded"
                title={`Dataset ID: ${manifest.dataset_id}`}
              >
                Dataset: {datasetLabel}
              </button>
            )}
            {computedCount + reusedCount > 0 && (
              <span className="text-xs text-gray-500">
                {computedCount} computed, {reusedCount} reused
              </span>
            )}

            <div className="ml-auto flex items-center gap-2">
              {manifest.status === 'running' && (
                <button
                  onClick={handleStop}
                  className="px-3 py-1 text-xs text-red-300 border border-red-700 hover:bg-red-900/30 rounded"
                >
                  Stop
                </button>
              )}
              <button
                onClick={handleProtect}
                className="px-3 py-1 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded"
              >
                {manifest.protected ? 'Unprotect' : 'Protect'}
              </button>
              <button
                onClick={() => { setShowComparePicker(true); if (cityRuns.length === 0) fetchCityRuns(slug!).then(setCityRuns).catch(() => {}) }}
                className="px-3 py-1 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded"
              >
                Compare
              </button>
              <button
                onClick={handleDelete}
                className="px-3 py-1 text-xs text-red-400 border border-red-800 hover:bg-red-900/30 rounded"
              >
                Delete
              </button>
            </div>
          </div>

          {/* Tab bar */}
          <div className="flex gap-0 mt-3 -mb-px">
            {(['stages', 'map', 'log', 'export'] as Tab[]).map(t => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-4 py-2 text-sm border-b-2 capitalize ${
                  tab === t
                    ? 'border-blue-500 text-white'
                    : 'border-transparent text-gray-500 hover:text-gray-300'
                }`}
              >
                {t}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-hidden">

        {/* ── Stages tab ──────────────────────────────────────────────────── */}
        {tab === 'stages' && (
          <div className="h-full flex">
            <div className="flex-1 relative">
              <ReactFlowProvider>
                <ReactFlow
                  nodes={rfNodes}
                  edges={rfEdges}
                  nodeTypes={NODE_TYPES}
                  edgeTypes={EDGE_TYPES}
                  fitView
                  minZoom={0.3}
                  className="bg-gray-950"
                >
                  <Background color="#374151" gap={24} />
                  <Controls />
                </ReactFlow>
              </ReactFlowProvider>

              <div className="absolute top-3 left-3 bg-gray-900/90 border border-gray-700 rounded p-2 text-xs space-y-1">
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded bg-green-700 border border-green-500 inline-block" />
                  Computed
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded bg-amber-700/60 border border-amber-500/60 inline-block" />
                  Reused
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded bg-blue-700 border border-blue-400 inline-block" />
                  Running
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded bg-gray-800 border-dashed border border-red-600 inline-block" />
                  Missing
                </div>
              </div>
            </div>

            {selectedNode && (
              <StageDetailPanel
                node={selectedNode}
                slug={slug!}
                runId={runId}
                manifest={manifest}
                onClose={() => setSelectedNode(null)}
                onNavigate={id => {
                  const target = dag?.nodes.find(n => n.id === id)
                  if (target) setSelectedNode(target)
                }}
                onForceRerun={handleForceRerun}
              />
            )}

          </div>
        )}

        {/* ── Map tab ─────────────────────────────────────────────────────── */}
        {tab === 'map' && (
          <div className="h-full relative flex">
            <div className="flex-1 h-full">
              <Map
                ref={mapRef}
                mapStyle="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
                initialViewState={{ longitude: -98.5795, latitude: 39.8283, zoom: 4 }}
                style={{ width: '100%', height: '100%' }}
                interactiveLayerIds={interactiveLayerIds}
                onLoad={() => setMapLoaded(true)}
                onClick={handleMapClick}
                cursor="pointer"
              >
                <MapLayers
                  layers={layers}
                  geojson={geojson}
                  destGeojson={destGeojson}
                  destOpacity={layers.destinations?.opacity ?? 0.8}
                  stressColumn={stressColumn}
                  censusScoreColumn={censusScoreColumn}
                />
                {popup && (
                  <Popup
                    longitude={popup.lng}
                    latitude={popup.lat}
                    anchor="bottom"
                    onClose={() => setPopup(null)}
                    closeButton={false}
                    className="maplibre-popup-no-padding"
                    maxWidth="none"
                  >
                    <PopupContent info={popup} />
                  </Popup>
                )}
              </Map>

              <button
                onClick={resetMapView}
                title="Reset to city bounds"
                className="absolute top-4 left-4 bg-gray-900/90 border border-gray-700 hover:border-gray-500 text-gray-300 hover:text-white text-xs px-2 py-1 rounded"
              >
                ⌖ Reset view
              </button>

              <MapLegend
                layers={layers}
                waysData={geojson['ways'] ?? null}
                destGeojson={destGeojson}
                stressColumn={stressColumn}
                censusScoreColumn={censusScoreColumn}
              />
            </div>

            <div className="absolute top-4 right-4 flex flex-col gap-2 items-end">
              <LayerSwitcher
                layers={Object.entries(layers).map(([id, cfg]) => ({
                  id,
                  label: cfg.label,
                  group: cfg.group,
                  visible: cfg.visible,
                  opacity: cfg.opacity,
                }))}
                onToggle={id => {
                  setPopup(null)
                  setLayers(prev => ({ ...prev, [id]: { ...prev[id], visible: !prev[id].visible } }))
                }}
                onOpacity={(id, v) => setLayers(prev => ({ ...prev, [id]: { ...prev[id], opacity: v } }))}
              />
              {/* Column selectors */}
              {layers.ways?.visible && (
                <div className="bg-gray-900/90 border border-gray-700 rounded p-2 text-xs">
                  <div className="text-gray-400 uppercase font-bold mb-1 text-[10px]">Road stress</div>
                  <select
                    value={stressColumn}
                    onChange={e => setStressColumn(e.target.value as StressColumn)}
                    className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-gray-200 w-full"
                  >
                    {STRESS_COLUMN_OPTIONS.map(o => (
                      <option key={o.value} value={o.value}>{o.label}</option>
                    ))}
                  </select>
                </div>
              )}
              {layers.census_blocks?.visible && (
                <div className="bg-gray-900/90 border border-gray-700 rounded p-2 text-xs">
                  <div className="text-gray-400 uppercase font-bold mb-1 text-[10px]">Block score</div>
                  <select
                    value={censusScoreColumn}
                    onChange={e => setCensusScoreColumn(e.target.value as ScoreColumn)}
                    className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-gray-200 w-full"
                  >
                    {SCORE_COLUMN_OPTIONS.map(o => (
                      <option key={o.value} value={o.value}>{o.label}</option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── Log tab ─────────────────────────────────────────────────────── */}
        {tab === 'log' && (
          <div className="h-full p-4 overflow-hidden flex flex-col">
            {manifest?.status === 'running' && (
              <div className="text-xs text-blue-400 mb-2 animate-pulse">● Live</div>
            )}
            <LogViewer logs={logs} />
          </div>
        )}

        {/* ── Export tab ──────────────────────────────────────────────────── */}
        {tab === 'export' && (
          <div className="h-full overflow-auto">
            <ExportPanel slug={slug!} runId={runId} />
          </div>
        )}
      </div>

      {showNewRun && (
        <NewRunModal
          slug={slug!}
          hasDataset={!!manifest.dataset_id}
          initialFromStage={forceFromStage}
          initialLikeRunId={runId}
          onClose={() => { setShowNewRun(false); setForceFromStage(undefined) }}
          onStarted={newRunId => {
            setShowNewRun(false)
            setForceFromStage(undefined)
            navigate(`/${slug}/runs/${newRunId}`)
          }}
        />
      )}

      {showComparePicker && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setShowComparePicker(false)}>
          <div className="bg-gray-900 border border-gray-700 rounded-xl w-96 max-h-[70vh] flex flex-col" onClick={e => e.stopPropagation()}>
            <div className="px-5 py-4 border-b border-gray-800 flex items-center justify-between">
              <div className="font-bold text-white">Compare with…</div>
              <button onClick={() => setShowComparePicker(false)} className="text-gray-500 hover:text-white">✕</button>
            </div>
            <div className="flex-1 overflow-y-auto p-2">
              {cityRuns.filter(r => r.run_id !== runId).length === 0 ? (
                <div className="text-gray-500 text-sm text-center py-8">No other runs available.</div>
              ) : (
                cityRuns.filter(r => r.run_id !== runId).map(r => (
                  <button
                    key={r.run_id}
                    onClick={() => { navigate(`/${slug}/compare?run_a=${runId}&run_b=${r.run_id}`); setShowComparePicker(false) }}
                    className="w-full text-left px-3 py-2 rounded hover:bg-gray-800 flex items-center justify-between gap-2"
                  >
                    <span className="text-white text-sm">{r.run_name || r.run_id.slice(0, 8)}</span>
                    <span className={`text-xs font-mono ${r.status === 'completed' || r.status === 'complete' ? 'text-green-400' : r.status === 'failed' ? 'text-red-400' : r.status === 'running' ? 'text-blue-400' : 'text-gray-400'}`}>{r.status}</span>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
