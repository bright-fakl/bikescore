import { useEffect, useState } from 'react'
import { Link, useParams, useNavigate } from 'react-router-dom'
import {
  listScenarios, getScenarioConfig, getScenarioRaw, putScenarioRaw, deleteScenarioAttribute,
  createScenario,
} from '../api/client'
import type { ScenarioInfo, ScenarioConfigResponse, ScenarioAttributeInfo } from '../api/types'
import RuleBuilder from './RuleBuilder'
import ScenarioDestinations from '../components/ScenarioDestinations'
import ScenarioAttributesList from '../components/ScenarioAttributesList'
import ScenarioAttributeEditor from '../components/ScenarioAttributeEditor'
import type { SaveTarget } from '../components/config/common'
import CategoryWeightsEditor from '../components/config/CategoryWeightsEditor'
import GraphConfigEditor from '../components/config/GraphConfigEditor'
import ScalarFieldsEditor from '../components/config/ScalarFieldsEditor'
import VariablesEditor from '../components/config/VariablesEditor'
import IntersectionAttributesEditor from '../components/config/IntersectionAttributesEditor'

const RULESETS = [
  'stress_segment', 'stress_intersection',
]

const TABS = ['Rules', 'Attributes', 'Destinations', 'Config'] as const
type Tab = typeof TABS[number]

function Badge({ children, tone = 'gray' }: { children: React.ReactNode; tone?: 'gray' | 'indigo' | 'green' }) {
  const cls = {
    gray: 'bg-gray-800 text-gray-400',
    indigo: 'bg-indigo-900/40 text-indigo-300 border border-indigo-800',
    green: 'bg-green-900/40 text-green-300 border border-green-800',
  }[tone]
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${cls}`}>{children}</span>
}

export default function ScenarioDetail() {
  const { name = '' } = useParams()
  const [info, setInfo] = useState<ScenarioInfo | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('Rules')
  const [advanced, setAdvanced] = useState(false)
  const [copyMsg, setCopyMsg] = useState<string | null>(null)
  const navigate = useNavigate()

  async function copyToEdit() {
    setCopyMsg(null)
    try {
      const raw = await getScenarioRaw(name)
      const copyName = `${name}-copy`
      await createScenario({ name: copyName, content: raw.content, base: name })
      navigate(`/_/scenarios/${encodeURIComponent(copyName)}`)
    } catch (e) {
      setCopyMsg(String((e as Error).message ?? e))
    }
  }

  useEffect(() => {
    listScenarios()
      .then(list => setInfo(list.find(s => s.name === name) ?? null))
      .catch(e => setError(String((e as Error).message ?? e)))
      .finally(() => setLoading(false))
  }, [name])

  if (loading) return <div className="min-h-screen bg-gray-950 flex items-center justify-center text-gray-500">Loading scenario…</div>
  if (error) return <div className="min-h-screen bg-gray-950 flex items-center justify-center text-red-400">{error}</div>

  const isReadOnly = info?.source === 'builtin' || info?.source === 'bundled'

  return (
    <div className="min-h-screen bg-gray-950 text-gray-200 p-6">
      <div className="max-w-5xl mx-auto">
        <div className="text-xs text-gray-500 mb-3">
          <Link to="/" className="hover:text-gray-300">Project</Link>
          <span className="mx-1.5">›</span>
          <Link to="/_/scenarios" className="hover:text-gray-300">Scenario library</Link>
          <span className="mx-1.5">›</span>
          <span className="text-gray-300 font-mono">{name}</span>
        </div>

        <div className="flex items-center gap-2 mb-1">
          <h1 className="text-xl font-semibold font-mono">{name}</h1>
          {info?.default && <Badge tone="green">default</Badge>}
          {info && <Badge tone={info.source === 'user' ? 'gray' : 'indigo'}>{info.source}</Badge>}
          {info?.type && <Badge>{info.type}</Badge>}
          <div className="ml-auto">
            <button
              onClick={() => setAdvanced(a => !a)}
              className={`px-3 py-1.5 text-xs rounded border ${advanced ? 'border-blue-600 text-blue-300' : 'border-gray-700 text-gray-400 hover:text-gray-200'}`}
            >
              {advanced ? 'Hide advanced (raw YAML)' : 'Advanced (raw YAML)'}
            </button>
          </div>
        </div>
        {info?.description && <p className="text-xs text-gray-500 mb-3">{info.description}</p>}

        {isReadOnly && (
          <div className="mb-4 p-3 bg-indigo-900/20 border border-indigo-900 rounded flex items-center gap-3">
            <div className="text-xs text-indigo-200">
              This is a {info?.source} scenario — its rules, attributes, destinations and config are read-only.
              Make an editable copy to change anything.
            </div>
            <button
              onClick={copyToEdit}
              className="ml-auto shrink-0 px-3 py-1.5 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded"
            >
              Copy to edit
            </button>
            {copyMsg && <span className="shrink-0 text-xs text-red-300">{copyMsg}</span>}
          </div>
        )}

        {advanced && <AdvancedYaml name={name} isReadOnly={isReadOnly} />}

        {/* Tabs */}
        <div className="flex gap-1 border-b border-gray-800 mb-4">
          {TABS.map(t => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-4 py-2 text-sm -mb-px border-b-2 ${tab === t ? 'border-blue-500 text-white' : 'border-transparent text-gray-500 hover:text-gray-300'}`}
            >
              {t}
            </button>
          ))}
        </div>

        {tab === 'Rules' && <RulesTab name={name} isReadOnly={!!isReadOnly} />}
        {tab === 'Attributes' && <AttributesTab name={name} isReadOnly={isReadOnly} />}
        {tab === 'Destinations' && <ScenarioDestinations scenarioName={name} isReadOnly={!!isReadOnly} />}
        {tab === 'Config' && <ConfigTab name={name} isReadOnly={!!isReadOnly} />}
      </div>
    </div>
  )
}

// ── Rules tab — ruleset selector + embedded RuleBuilder ───────────────────────

function RulesTab({ name, isReadOnly }: { name: string; isReadOnly?: boolean }) {
  const [ruleset, setRuleset] = useState(RULESETS[0])
  return (
    <div>
      <div className="flex items-center gap-2 mb-4">
        <span className="text-xs text-gray-500">Ruleset:</span>
        <select
          aria-label="ruleset-select"
          className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-sm text-white font-mono"
          value={ruleset}
          onChange={e => setRuleset(e.target.value)}
        >
          {RULESETS.map(r => <option key={r} value={r}>{r}</option>)}
        </select>
      </div>
      <RuleBuilder key={`${name}:${ruleset}`} scenarioName={name} ruleset={ruleset} embedded readOnly={isReadOnly} />
    </div>
  )
}

// ── Attributes tab — list + add/edit editor ─────────────────────────────────────

function AttributesTab({ name, isReadOnly }: { name: string; isReadOnly?: boolean }) {
  const [editorOpen, setEditorOpen] = useState(false)
  const [editing, setEditing] = useState<ScenarioAttributeInfo | undefined>()
  const [refreshKey, setRefreshKey] = useState(0)

  if (editorOpen) {
    return (
      <ScenarioAttributeEditor
        scenarioName={name}
        initial={editing}
        onSave={() => { setEditorOpen(false); setRefreshKey(k => k + 1) }}
        onCancel={() => setEditorOpen(false)}
      />
    )
  }
  return (
    <div className="space-y-6">
      <ScenarioAttributesList
        scenarioName={name}
        isReadOnly={!!isReadOnly}
        refreshKey={refreshKey}
        onAdd={() => { setEditing(undefined); setEditorOpen(true) }}
        onEdit={feat => { setEditing(feat); setEditorOpen(true) }}
        onRemove={async featName => {
          await deleteScenarioAttribute(name, featName)
          setRefreshKey(k => k + 1)
        }}
      />
      <IntersectionAttributesSection name={name} isReadOnly={!!isReadOnly} />
    </div>
  )
}

// ── Intersection attributes — mandated presence, editable matchers (D5) ───────
// Hosted under Attributes (not Config): they are attributes whose four consumed
// names are fixed (server-declared as required), but whose node-tag matchers edit.

function IntersectionAttributesSection({ name, isReadOnly }: { name: string; isReadOnly: boolean }) {
  const [config, setConfig] = useState<ScenarioConfigResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    getScenarioConfig(name)
      .then(setConfig)
      .catch(e => setError(String((e as Error).message ?? e)))
  }, [name, reloadKey])

  if (error) return <div className="text-xs text-red-400">{error}</div>
  if (!config) return <div className="text-xs text-gray-600">Loading intersection attributes…</div>

  const has = (k: string) => Object.prototype.hasOwnProperty.call(config.declared, k)
  const target: SaveTarget = { kind: 'scenario', name }

  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold text-gray-400">
        Intersection attributes (mandated; matchers editable)
      </div>
      <p className="text-[11px] text-gray-500">
        The attributes the stress model marks as required must always be present;
        only their node-tag matchers are editable. They are node attributes, not
        free-form way attributes.
      </p>
      <IntersectionAttributesEditor
        target={target}
        attributes={config.effective.intersection_attributes}
        overridden={has('intersection_attributes')}
        isReadOnly={isReadOnly}
        onSaved={() => setReloadKey(k => k + 1)}
      />
    </div>
  )
}

// ── Config tab — structured editors (Phase 34m) ──────────────────────────────

function ConfigTab({ name, isReadOnly }: { name: string; isReadOnly?: boolean }) {
  const [config, setConfig] = useState<ScenarioConfigResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    getScenarioConfig(name)
      .then(setConfig)
      .catch(e => setError(String((e as Error).message ?? e)))
  }, [name, reloadKey])

  if (error) return <div className="text-xs text-red-400">{error}</div>
  if (!config) return <div className="text-xs text-gray-600">Loading config…</div>

  const eff = config.effective
  const declared = config.declared
  const has = (k: string) => Object.prototype.hasOwnProperty.call(declared, k)
  const reload = () => setReloadKey(k => k + 1)
  const target: SaveTarget = { kind: 'scenario', name }

  return (
    <div className="space-y-4">
      <p className="text-xs text-gray-500">
        Each section saves independently. <span className="text-indigo-300">Overridden</span> means this
        scenario sets the value; <span className="text-gray-400">inherited</span> takes the built-in default.
      </p>

      <CategoryWeightsEditor
        target={target}
        people={eff.scoring.people}
        weights={eff.scoring.category_weights}
        overridden={has('scoring')}
        isReadOnly={isReadOnly}
        onSaved={reload}
      />
      <GraphConfigEditor
        target={target}
        graph={eff.graph}
        overridden={has('graph')}
        isReadOnly={isReadOnly}
        onSaved={reload}
      />
      <ScalarFieldsEditor
        target={target} title="Globals" domain="globals"
        values={eff.globals}
        overridden={has('globals')}
        isReadOnly={isReadOnly}
        onSaved={reload}
      />
      <ScalarFieldsEditor
        target={target} title="Connectivity" domain="connectivity"
        values={eff.connectivity}
        overridden={has('connectivity')}
        isReadOnly={isReadOnly}
        onSaved={reload}
      />
      <ScalarFieldsEditor
        target={target} title="City overrides" domain="city"
        values={eff.city}
        overridden={has('city')}
        isReadOnly={isReadOnly}
        onSaved={reload}
      />
      <VariablesEditor
        target={target}
        variables={eff.variables}
        overridden={has('variables')}
        isReadOnly={isReadOnly}
        onSaved={reload}
        undeclared={config.undeclared_variables}
        nullVars={config.null_variables}
      />
    </div>
  )
}

// ── Advanced raw-YAML escape hatch (server-rendered string; no client YAML) ───

function AdvancedYaml({ name, isReadOnly }: { name: string; isReadOnly?: boolean }) {
  const [content, setContent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getScenarioRaw(name)
      .then(c => setContent(c.content))
      .catch(e => setError(String((e as Error).message ?? e)))
  }, [name])

  async function save() {
    if (content === null) return
    setSaving(true); setError(null); setMsg(null)
    try {
      await putScenarioRaw(name, content)
      setMsg('Saved')
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mb-4 bg-gray-900 border border-gray-800 rounded p-3 space-y-2">
      <div className="flex items-center gap-2">
        <span className="text-xs font-semibold text-gray-300">Raw scenario YAML</span>
        {msg && <span className="text-xs text-green-400">{msg}</span>}
        {error && <span className="text-xs text-red-400">{error}</span>}
        {!isReadOnly && (
          <button
            onClick={save}
            disabled={saving || content === null}
            className="ml-auto px-3 py-1 text-xs bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40"
          >
            {saving ? 'Saving…' : 'Save YAML'}
          </button>
        )}
      </div>
      <textarea
        aria-label="raw-yaml"
        className="w-full h-72 bg-gray-950 border border-gray-700 rounded px-3 py-2 text-xs font-mono text-gray-200"
        value={content ?? ''}
        onChange={e => setContent(e.target.value)}
        readOnly={isReadOnly}
        spellCheck={false}
      />
    </div>
  )
}
