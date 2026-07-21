import { useEffect, useState } from 'react'
import Map, { Source, Layer } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'

import { fetchSpatialDelta } from '../api/client'
import type { SpatialDeltaFeatureCollection } from '../api/types'

interface Props {
  citySlug: string
  runIdA: string
  runIdB: string
}

const DELTA_COLOR_EXPRESSION = [
  'match', ['get', 'delta_class'],
  'improved', '#22c55e',
  'worsened', '#ef4444',
  '#9ca3af',
]

export default function SpatialDeltaMap({ citySlug, runIdA, runIdB }: Props) {
  const [data, setData] = useState<SpatialDeltaFeatureCollection | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    fetchSpatialDelta(citySlug, runIdA, runIdB)
      .then(setData)
      .catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }, [citySlug, runIdA, runIdB])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 text-gray-500">Loading map…</div>
    )
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-96 text-gray-400">
        No stress output available for one or both runs
      </div>
    )
  }

  return (
    <div className="relative h-[600px]">
      <Map
        mapStyle="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
        initialViewState={{ longitude: -98.5795, latitude: 39.8283, zoom: 4 }}
        style={{ width: '100%', height: '100%' }}
      >
        {data && (
          <Source id="spatial-delta" type="geojson" data={data as never}>
            <Layer
              id="spatial-delta-line"
              type="line"
              paint={{
                'line-color': DELTA_COLOR_EXPRESSION as never,
                'line-width': [
                  'interpolate', ['linear'], ['zoom'],
                  10, 1,
                  15, 3,
                ] as never,
                'line-opacity': 0.9,
              }}
            />
          </Source>
        )}
      </Map>

      <div className="absolute bottom-4 left-4 bg-gray-900/90 border border-gray-800 rounded-lg px-3 py-2 text-xs text-gray-300 space-y-1">
        <div className="flex items-center gap-2">
          <span className="inline-block w-3 h-3 rounded-sm" style={{ backgroundColor: '#22c55e' }} />
          Improved
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-block w-3 h-3 rounded-sm" style={{ backgroundColor: '#ef4444' }} />
          Worsened
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-block w-3 h-3 rounded-sm" style={{ backgroundColor: '#9ca3af' }} />
          Unchanged
        </div>
      </div>
    </div>
  )
}
