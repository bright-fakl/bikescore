import { useEffect, useMemo, useState } from 'react'
import { useParams, useSearchParams, Link } from 'react-router-dom'
import {
  fetchRuleCatalog, fetchRuleDecision, validateDecision, analyzeDecision,
  listScenarios, saveScenarioRuleset, createScenario,
} from '../api/client'
import type {
  RuleCatalog, RuleDecisionResponse, DecisionClause,
  TerseDecisionDoc, TerseMatcher, TerseRule,
  ForSpec, ZipFor, CartesianFor,
  ValidationResult, AnalyzeResult, ScenarioInfo,
} from '../api/types'
import { isZipFor } from '../api/types'

const NUMERIC_OPS = new Set(['lt', 'le', 'gt', 'ge'])
const UNARY_OPS = new Set(['present', 'absent', 'is_null'])
const LIST_OPS = new Set(['in', 'not_in'])

// The closed DSL op set (bikescore_bna.decision.ops.OPS). Used as the catalog for the
// controlled "decision" mode (a way-attribute's `compute`), which has no ruleset
// endpoint to source a typed field catalog from — fields are free-form OSM tags.
const FREEFORM_OPS = ['eq', 'ne', 'in', 'not_in', 'present', 'absent', 'is_null', 'lt', 'le', 'gt', 'ge']
const FREEFORM_CATALOG: RuleCatalog = {
  ruleset: '', fields: [], ops: FREEFORM_OPS,
  unary_ops: ['present', 'absent', 'is_null'], list_ops: ['in', 'not_in'],
}

function clone<T>(x: T): T { return JSON.parse(JSON.stringify(x)) }

// ── terse ⇆ clause conversion (Phase 35m) ─────────────────────────────────────
//
// The builder edits the compact authored form: a `when` is field→matcher, a `for:`
// sweep stays un-expanded, and named `sets:` are referenced by `$name`. The clause
// row UI (RuleRow) still works in {field, op, value} terms, so each terse `when` is
// projected to a clause list for display and rebuilt to terse on every edit. The
// `use:` predicate-splice key (Phase 36g) is handled out-of-band (a predicate-ref
// selector), so it is excluded from the projected clause list.

function matcherToClauses(field: string, matcher: TerseMatcher): DecisionClause[] {
  if (Array.isArray(matcher)) return [{ field, op: 'in', value: matcher }]
  if (matcher !== null && typeof matcher === 'object') {
    return Object.entries(matcher).map(([op, val]) =>
      UNARY_OPS.has(op) ? { field, op } : { field, op, value: val })
  }
  if (typeof matcher === 'string') {
    if (UNARY_OPS.has(matcher)) return [{ field, op: matcher }]
    if (matcher.startsWith('$var:')) return [{ field, op: 'eq', value: matcher }]
    if (matcher.startsWith('$')) return [{ field, op: 'in', value: matcher }]  // named-set ref
    return [{ field, op: 'eq', value: matcher }]
  }
  return [{ field, op: 'eq', value: matcher }]
}

function whenToClauses(when: Record<string, TerseMatcher>): DecisionClause[] {
  const out: DecisionClause[] = []
  for (const [field, matcher] of Object.entries(when)) {
    if (field === 'use') continue  // predicate splice — surfaced as a separate selector
    out.push(...matcherToClauses(field, matcher))
  }
  return out
}

function clausesToWhen(clauses: DecisionClause[]): Record<string, TerseMatcher> {
  const when: Record<string, TerseMatcher> = {}
  for (const c of clauses) {
    let matcher: TerseMatcher
    if (UNARY_OPS.has(c.op)) matcher = c.op
    else if (c.op === 'eq') matcher = c.value as TerseMatcher
    else if (c.op === 'in') matcher = c.value as TerseMatcher  // list, or `$set` string
    else matcher = { [c.op]: c.value }
    const existing = when[c.field]
    if (existing !== undefined
        && existing && typeof existing === 'object' && !Array.isArray(existing)
        && matcher && typeof matcher === 'object' && !Array.isArray(matcher)) {
      // Two ranged ops on the same field (e.g. {ge: 1, le: 25}) merge into one matcher.
      when[c.field] = { ...existing, ...matcher }
    } else {
      when[c.field] = matcher
    }
  }
  return when
}

// The `use:` predicate-splice as a normalized name list.
function usedPredicates(when?: Record<string, TerseMatcher>): string[] {
  if (!when || !('use' in when)) return []
  const u = when.use
  return Array.isArray(u) ? u.map(String) : [String(u)]
}

function coerceSetValue(raw: string): unknown {
  const t = raw.trim()
  if (t.startsWith('{') || t.startsWith('[')) {
    try { return JSON.parse(t) } catch { return raw }
  }
  if (t === 'true') return true
  if (t === 'false') return false
  if (t !== '' && !isNaN(Number(t))) return Number(t)
  return raw
}

// ── zip (paired) `for:` helpers (Phase 37) ────────────────────────────────────
//
// A `for:` is either cartesian (`{var: [values]}`) or zip/paired (`[{var: value}]`).
// `isZipFor` discriminates. A node carrying a `.for` (a pass or a rule) is a holder.
type ForHolder = { for?: ForSpec }

// The union of binding keys in first-seen order — the zip table's columns.
function zipColumns(zip: ZipFor): string[] {
  const cols: string[] = []
  for (const b of zip) for (const k of Object.keys(b)) if (!cols.includes(k)) cols.push(k)
  return cols
}

// Structural warnings for a `for:` (either form): empty-sweep (cartesian var with no
// values), empty-zip (no bindings), ragged-zip (bindings with differing vars), and an
// empty binding row. All compile but silently expand to zero / surprising rules.
function forIssues(forSpec: ForSpec | undefined, where: string): { code: string; message: string }[] {
  const out: { code: string; message: string }[] = []
  if (forSpec === undefined) return out
  if (isZipFor(forSpec)) {
    if (forSpec.length === 0) { out.push({ code: 'empty-zip', message: `zip sweep in ${where} has no bindings (expands to zero rules)` }); return out }
    const keysets = new Set(forSpec.map(b => Object.keys(b).sort().join('|')))
    if (keysets.size > 1) out.push({ code: 'ragged-zip', message: `zip sweep in ${where} has bindings with differing variables` })
    forSpec.forEach((b, bi) => { if (Object.keys(b).length === 0) out.push({ code: 'empty-binding', message: `zip binding #${bi} in ${where} is empty` }) })
  } else {
    for (const [v, vals] of Object.entries(forSpec)) {
      if (vals.length === 0) out.push({ code: 'empty-sweep', message: `sweep var <${v}> in ${where} has no values (expands to zero rules)` })
    }
  }
  return out
}

// ── recursive rule-tree addressing (Phase 36g) ────────────────────────────────
//
// A rule lives at a path `[passIndex, ...childIndices]`. A *container* path is a pass
// (`[pi]`, whose array is `passes[pi].rules`) or a scope/block node (`[pi, …]`, whose
// array is that node's `rules`). A node is a leaf when it carries `set`, a scope/block
// when it carries `rules`.
type Path = number[]

function parentArrayOf(d: TerseDecisionDoc, path: Path): TerseRule[] {
  let arr = d.passes[path[0]].rules
  for (let k = 1; k < path.length - 1; k++) {
    const child = arr[path[k]]
    if (!child.rules) child.rules = []
    arr = child.rules
  }
  return arr
}
function ruleNodeAt(d: TerseDecisionDoc, path: Path): TerseRule {
  return parentArrayOf(d, path)[path[path.length - 1]]
}
function containerArray(d: TerseDecisionDoc, cpath: Path): TerseRule[] {
  if (cpath.length === 1) return d.passes[cpath[0]].rules
  const node = ruleNodeAt(d, cpath)
  if (!node.rules) node.rules = []
  return node.rules
}

interface RuleBuilderProps {
  // When embedded inside the scenario detail page the ruleset + scenario are
  // supplied as props (no route params), and the chrome collapses to a compact bar.
  scenarioName?: string
  ruleset?: string
  embedded?: boolean
  // Built-in / bundled scenarios are inspectable but not editable.
  readOnly?: boolean
  // Phase 35k/35m — controlled "decision" mode. When `onDecisionChange` is supplied
  // the builder edits the passed-in `decision` directly (a way-attribute's `compute`,
  // in the terse form) instead of fetching/saving a ruleset; the parent owns
  // persistence, so the builder renders only the rule-editing body.
  decision?: TerseDecisionDoc
  onDecisionChange?: (d: TerseDecisionDoc) => void
  catalog?: RuleCatalog
  outputFields?: string[]
}

export default function RuleBuilder(props: RuleBuilderProps = {}) {
  const params = useParams()
  const slug = params.slug ?? ''
  const ruleset = props.ruleset ?? params.ruleset ?? ''
  const embedded = props.embedded ?? false
  const readOnly = props.readOnly ?? false
  const controlled = props.onDecisionChange !== undefined
  const [search] = useSearchParams()
  const seedScenario = props.scenarioName ?? search.get('scenario') ?? ''

  const [catalog, setCatalog] = useState<RuleCatalog | null>(
    () => controlled ? (props.catalog ?? FREEFORM_CATALOG) : null
  )
  const [meta, setMeta] = useState<RuleDecisionResponse | null>(null)
  const [decision, setDecision] = useState<TerseDecisionDoc | null>(
    () => controlled && props.decision ? clone(props.decision) : null
  )
  const [library, setLibrary] = useState<ScenarioInfo[]>([])
  const [loading, setLoading] = useState(!controlled)
  const [error, setError] = useState<string | null>(null)
  const [validation, setValidation] = useState<ValidationResult | null>(null)
  const [analysis, setAnalysis] = useState<AnalyzeResult | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [saveOpen, setSaveOpen] = useState(false)
  const [saveTarget, setSaveTarget] = useState(seedScenario)
  const [newName, setNewName] = useState('')
  const [saveMsg, setSaveMsg] = useState<string | null>(null)
  // Server compile error (422) from the last save attempt — shown inline (Phase 36g).
  const [saveError, setSaveError] = useState<string | null>(null)

  useEffect(() => {
    if (controlled) return  // controlled mode seeds decision/catalog from props
    if (!ruleset) return
    // Rules belong to scenarios (Phase 34j): the builder loads/saves against the
    // scenario named in ?scenario=… (or the scenarioName prop), not the city.
    if (!seedScenario) {
      setError('Open the rule-builder from a scenario.')
      setLoading(false)
      return
    }
    setLoading(true)
    Promise.all([
      fetchRuleCatalog(ruleset),
      fetchRuleDecision(seedScenario, ruleset),
      listScenarios().catch(() => []),
    ]).then(([cat, m, lib]) => {
      setCatalog(cat); setMeta(m); setDecision(clone(m.terse)); setLibrary(lib)
    }).catch(e => setError(String((e as Error).message ?? e)))
      .finally(() => setLoading(false))
  }, [seedScenario, ruleset, controlled])

  // Re-validate (debounced) whenever the decision changes. Skipped in controlled
  // mode: the validate endpoint is keyed by ruleset, and an attribute has none.
  useEffect(() => {
    if (!decision || controlled) return
    const t = setTimeout(() => {
      validateDecision(ruleset, decision).then(setValidation).catch(() => {})
    }, 300)
    return () => clearTimeout(t)
  }, [decision, ruleset, controlled])

  const fieldTypes = useMemo(() => {
    const m: Record<string, string> = {}
    catalog?.fields.forEach(f => { m[f.name] = f.type })
    return m
  }, [catalog])

  const predicateNames = useMemo(
    () => Object.keys(decision?.predicates ?? {}), [decision])

  // Client-side structural guard (Phase 35m/36g): degenerate empty passes / sweep vars /
  // named sets compile but silently do nothing; a scope node with no children, or a node
  // carrying both `set` and `rules`, the loader rejects. Surface them before save.
  const localIssues = useMemo(() => {
    const out: { code: string; message: string }[] = []
    if (!decision) return out
    for (const [name, members] of Object.entries(decision.sets ?? {})) {
      if (members.length === 0) out.push({ code: 'empty-set', message: `named set $${name} has no members (matches nothing)` })
    }
    const label = (n: TerseRule, i: number) => n.id ?? `#${i}`
    function walkNode(n: TerseRule, i: number, where: string) {
      if (n.set && n.rules) out.push({ code: 'set-and-rules', message: `rule ${label(n, i)} in ${where} has both set and rules (a scope carries only when + child rules)` })
      out.push(...forIssues(n.for, `${where} rule ${label(n, i)}`))
      if (n.rules) {
        if (n.rules.length === 0) out.push({ code: 'empty-scope', message: `scope ${label(n, i)} in ${where} has no child rules` })
        n.rules.forEach((c, ci) => walkNode(c, ci, `${where} › ${label(n, i)}`))
      }
    }
    for (const pass of decision.passes) {
      out.push(...forIssues(pass.for, `pass “${pass.name}”`))
      if (pass.rules.length === 0 && !pass.default) {
        out.push({ code: 'empty-pass', message: `pass “${pass.name}” has no rules` })
      }
      pass.rules.forEach((n, i) => walkNode(n, i, `pass “${pass.name}”`))
    }
    return out
  }, [decision])

  function enumCandidates(field: string): (string | number | boolean)[] {
    const spec = catalog?.fields.find(f => f.name === field)
    const fromDomain = spec?.domain ?? []
    const fromObserved = (meta?.field_values?.[field] as (string | number | boolean)[]) ?? []
    const all = [...fromDomain]
    for (const v of fromObserved) if (!all.includes(v)) all.push(v)
    return all
  }

  function opsForField(field: string): string[] {
    if (!catalog) return []
    const t = fieldTypes[field]
    // Unknown field type (free-form attribute fields): expose the full op set, so
    // numeric comparisons stay available without a typed catalog.
    if (!t) return catalog.ops
    return catalog.ops.filter(op => !(NUMERIC_OPS.has(op) && t !== 'int' && t !== 'float'))
  }

  function update(mutate: (d: TerseDecisionDoc) => void) {
    setDecision(prev => {
      if (!prev) return prev
      const next = clone(prev); mutate(next)
      if (props.onDecisionChange) props.onDecisionChange(next)
      return next
    })
  }

  // ── clause editing (projected through a node's terse `when`) ──
  function editClauses(path: Path, fn: (clauses: DecisionClause[]) => void) {
    update(d => {
      const node = ruleNodeAt(d, path)
      const use = node.when && 'use' in node.when ? node.when.use : undefined
      const clauses = whenToClauses(node.when ?? {})
      fn(clauses)
      const when = clausesToWhen(clauses)
      if (use !== undefined) when.use = use
      if (Object.keys(when).length === 0) delete node.when
      else node.when = when
    })
  }
  function setClause(path: Path, ci: number, patch: Partial<DecisionClause>) {
    editClauses(path, clauses => {
      const c = clauses[ci]
      Object.assign(c, patch)
      if (UNARY_OPS.has(c.op)) delete c.value
    })
  }
  function coerceClauseValue(field: string, raw: string, op: string): unknown {
    if (LIST_OPS.has(op)) {
      // A `$name` set reference stays a single token (compiles to `in` a named set).
      if (raw.trim().startsWith('$')) return raw.trim()
      return raw.split(',').map(s => s.trim()).filter(Boolean).map(s => coerceScalar(field, s))
    }
    return coerceScalar(field, raw)
  }
  function coerceScalar(field: string, raw: string): unknown {
    const t = fieldTypes[field]
    if ((t === 'int' || t === 'float') && raw !== '' && !isNaN(Number(raw))) return Number(raw)
    return raw
  }
  function addClause(path: Path) {
    editClauses(path, clauses =>
      clauses.push({ field: catalog?.fields[0]?.name ?? '', op: 'eq', value: '' }))
  }
  function removeClause(path: Path, ci: number) {
    editClauses(path, clauses => clauses.splice(ci, 1))
  }

  // ── `use:` predicate-splice toggle ──
  function toggleUse(path: Path, name: string) {
    update(d => {
      const node = ruleNodeAt(d, path)
      const cur = new Set(usedPredicates(node.when))
      if (cur.has(name)) cur.delete(name); else cur.add(name)
      const list = [...cur]
      const when = { ...(node.when ?? {}) }
      if (list.length === 0) delete when.use
      else when.use = list
      if (Object.keys(when).length === 0) delete node.when
      else node.when = when
    })
  }

  // ── set editing ──
  function setSetValue(path: Path, key: string, raw: string) {
    update(d => { const n = ruleNodeAt(d, path); (n.set ??= {})[key] = coerceSetValue(raw) })
  }

  // ── rule add / remove / reorder (path-addressed) ──
  function defaultSetObj(): Record<string, unknown> {
    const outs = meta?.output_fields ?? props.outputFields ?? []
    const o: Record<string, unknown> = {}
    if (outs[0]) o[outs[0]] = 0
    return o
  }
  function addLeafRule(cpath: Path) {
    update(d => { containerArray(d, cpath).push({ id: `rule_${Date.now()}`, when: {}, set: defaultSetObj() }) })
  }
  function addScopeRule(cpath: Path) {
    update(d => { containerArray(d, cpath).push({ id: `scope_${Date.now()}`, when: {}, rules: [] }) })
  }
  function addScopeDefault(cpath: Path) {
    // A `when`-less leaf — the scope/pass fall-through default.
    update(d => { containerArray(d, cpath).push({ id: `default_${Date.now()}`, set: defaultSetObj() }) })
  }
  function removeRule(path: Path) {
    update(d => { parentArrayOf(d, path).splice(path[path.length - 1], 1) })
  }
  function moveRule(path: Path, dir: -1 | 1) {
    update(d => {
      const arr = parentArrayOf(d, path)
      const i = path[path.length - 1]
      const j = i + dir
      if (j < 0 || j >= arr.length) return
      ;[arr[i], arr[j]] = [arr[j], arr[i]]
    })
  }

  // ── block `for:` sweep on a scope node ──
  function setBlockForValues(path: Path, varName: string, raw: string) {
    update(d => {
      const n = ruleNodeAt(d, path)
      const vals = raw.split(',').map(s => s.trim()).filter(Boolean)
      n.for = { ...((n.for as CartesianFor) ?? {}), [varName]: vals }
    })
  }
  function addBlockForVar(path: Path, name: string) {
    const v = name.trim(); if (!v) return
    update(d => {
      const n = ruleNodeAt(d, path)
      const f = { ...((n.for as CartesianFor) ?? {}) }
      if (!(v in f)) f[v] = []
      n.for = f
    })
  }
  function removeBlockForVar(path: Path, varName: string) {
    update(d => {
      const n = ruleNodeAt(d, path)
      const f = { ...((n.for as CartesianFor) ?? {}) }
      delete f[varName]
      if (Object.keys(f).length === 0) delete n.for
      else n.for = f
    })
  }

  // ── zip (paired) `for:` sweep — pass-level and block-level (Phase 37) ──
  // Generic mutators over a holder accessor (a pass or a rule node carrying `.for`);
  // pass/block wrappers below bind the accessor. The zip table is stored verbatim.
  function zipOf(h: ForHolder): ZipFor { return isZipFor(h.for) ? h.for : [] }
  function setZipCell(get: (d: TerseDecisionDoc) => ForHolder, row: number, key: string, raw: string) {
    update(d => { const z = zipOf(get(d)); if (z[row]) z[row][key] = raw })
  }
  function addZipBinding(get: (d: TerseDecisionDoc) => ForHolder) {
    update(d => {
      const h = get(d); const z = zipOf(h)
      const row: Record<string, string | number | boolean> = {}
      for (const c of zipColumns(z)) row[c] = ''
      h.for = [...z, row]
    })
  }
  function removeZipBinding(get: (d: TerseDecisionDoc) => ForHolder, row: number) {
    update(d => { const h = get(d); if (isZipFor(h.for)) h.for.splice(row, 1) })
  }
  function addZipVar(get: (d: TerseDecisionDoc) => ForHolder, name: string) {
    const v = name.trim(); if (!v) return
    update(d => { for (const b of zipOf(get(d))) if (!(v in b)) b[v] = '' })
  }
  function removeZipVar(get: (d: TerseDecisionDoc) => ForHolder, name: string) {
    update(d => { for (const b of zipOf(get(d))) delete b[name] })
  }
  function seedZip(get: (d: TerseDecisionDoc) => ForHolder) {
    update(d => { get(d).for = [{}] })  // one empty binding to start editing from
  }
  const passGet = (pi: number) => (d: TerseDecisionDoc) => d.passes[pi] as ForHolder
  const blockGet = (path: Path) => (d: TerseDecisionDoc) => ruleNodeAt(d, path) as ForHolder

  // Path-addressed block wrappers (passed through NodeCtx to the recursive RuleNode).
  function setBlockZipCell(path: Path, row: number, key: string, raw: string) { setZipCell(blockGet(path), row, key, raw) }
  function addBlockZipBinding(path: Path) { addZipBinding(blockGet(path)) }
  function removeBlockZipBinding(path: Path, row: number) { removeZipBinding(blockGet(path), row) }
  function addBlockZipVar(path: Path, name: string) { addZipVar(blockGet(path), name) }
  function removeBlockZipVar(path: Path, name: string) { removeZipVar(blockGet(path), name) }
  function seedBlockZip(path: Path) { seedZip(blockGet(path)) }

  // ── pass-level sweep + named-set editing ──
  function setForValues(pi: number, varName: string, raw: string) {
    update(d => {
      const vals = raw.split(',').map(s => s.trim()).filter(Boolean)
      d.passes[pi].for = { ...((d.passes[pi].for as CartesianFor) ?? {}), [varName]: vals }
    })
  }
  function setSetMembers(name: string, raw: string) {
    update(d => {
      const vals = raw.split(',').map(s => s.trim()).filter(Boolean)
      d.sets = { ...(d.sets ?? {}), [name]: vals }
    })
  }

  // ── structural add/remove: passes, sweep vars, named sets, predicates ──
  function addPass() {
    update(d => {
      const used = new Set(d.passes.map(p => p.name))
      let n = d.passes.length + 1
      while (used.has(`pass_${n}`)) n++
      d.passes.push({ name: `pass_${n}`, rules: [] })
    })
  }
  function removePass(pi: number) {
    update(d => {
      const removed = d.passes[pi].name
      d.passes.splice(pi, 1)
      // Drop dangling `after:` references so the ruleset still topo-sorts on load.
      for (const p of d.passes) if (p.after === removed) delete p.after
    })
  }
  function renamePass(pi: number, name: string) {
    update(d => {
      const old = d.passes[pi].name
      d.passes[pi].name = name
      for (const p of d.passes) if (p.after === old) p.after = name
    })
  }
  function addForVar(pi: number, name: string) {
    const v = name.trim()
    if (!v) return
    update(d => {
      const f = { ...((d.passes[pi].for as CartesianFor) ?? {}) }
      if (!(v in f)) f[v] = []
      d.passes[pi].for = f
    })
  }
  function removeForVar(pi: number, varName: string) {
    update(d => {
      const f = { ...((d.passes[pi].for as CartesianFor) ?? {}) }
      delete f[varName]
      if (Object.keys(f).length === 0) delete d.passes[pi].for
      else d.passes[pi].for = f
    })
  }
  function addSet(name: string) {
    const n = name.trim()
    if (!n) return
    update(d => {
      const sets = { ...(d.sets ?? {}) }
      if (!(n in sets)) sets[n] = []
      d.sets = sets
    })
  }
  function removeSet(name: string) {
    update(d => {
      const sets = { ...(d.sets ?? {}) }
      delete sets[name]
      if (Object.keys(sets).length === 0) delete d.sets
      else d.sets = sets
    })
  }
  function addPredicate(name: string) {
    const n = name.trim(); if (!n) return
    update(d => {
      const preds = { ...(d.predicates ?? {}) }
      if (!(n in preds)) preds[n] = {}
      d.predicates = preds
    })
  }
  function removePredicate(name: string) {
    update(d => {
      const preds = { ...(d.predicates ?? {}) }
      delete preds[name]
      if (Object.keys(preds).length === 0) delete d.predicates
      else d.predicates = preds
    })
  }
  function editPredicateClauses(name: string, fn: (clauses: DecisionClause[]) => void) {
    update(d => {
      const preds = { ...(d.predicates ?? {}) }
      const clauses = whenToClauses((preds[name] ?? {}) as Record<string, TerseMatcher>)
      fn(clauses)
      preds[name] = clausesToWhen(clauses)
      d.predicates = preds
    })
  }

  async function runAnalyze() {
    if (!decision) return
    setAnalyzing(true)
    try { setAnalysis(await analyzeDecision(ruleset, decision, meta?.output_fields?.[0])) }
    catch (e) { setError(String((e as Error).message ?? e)) }
    finally { setAnalyzing(false) }
  }

  async function doSave() {
    if (!decision) return
    setSaveMsg(null); setSaveError(null)
    try {
      let target = saveTarget
      if (target === '__new__') {
        if (!newName.trim()) return
        await createScenario({ name: newName.trim() })
        target = newName.trim()
      }
      await saveScenarioRuleset(target, ruleset, decision)
      setSaveMsg(`Saved to scenario “${target}”`)
      setSaveOpen(false)
      setLibrary(await listScenarios())
    } catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  // Embedded mode: the scenario is fixed, so the Save button writes straight to it.
  async function quickSave() {
    if (!decision) return
    setSaveMsg(null); setSaveError(null)
    try {
      await saveScenarioRuleset(seedScenario, ruleset, decision)
      setSaveMsg('Saved')
    } catch (e) { setSaveError(String((e as Error).message ?? e)) }
  }

  if (loading) return <div className={embedded ? 'p-6 text-gray-500' : 'min-h-screen bg-gray-950 flex items-center justify-center text-gray-500'}>Loading rule-builder…</div>
  if (error || !decision || !catalog || (!controlled && !meta)) return <div className={embedded ? 'p-6 text-red-400' : 'min-h-screen bg-gray-950 flex items-center justify-center text-red-400'}>{error ?? 'Failed to load'}</div>

  const ctx: NodeCtx = {
    readOnly, catalog, predicateNames,
    enumCandidates, opsForField, coerceClauseValue,
    setClause, addClause, removeClause, setSetValue, toggleUse,
    addLeafRule, addScopeRule, addScopeDefault, removeRule, moveRule,
    setBlockForValues, addBlockForVar, removeBlockForVar,
    setBlockZipCell, addBlockZipBinding, removeBlockZipBinding,
    addBlockZipVar, removeBlockZipVar, seedBlockZip,
  }

  const sets = decision.sets ?? {}
  const setsCard = (!readOnly || Object.keys(sets).length > 0) && (
    <div className="bg-gray-900 border border-gray-800 rounded-lg" data-testid="sets-panel">
      <div className="px-4 py-2 border-b border-gray-800 text-xs font-semibold text-gray-400 font-mono">sets</div>
      <div className="p-3 space-y-1.5">
        {Object.entries(sets).map(([name, members]) => (
          <div key={name} className="flex items-center gap-2">
            <span className="font-mono text-xs text-amber-300 w-40">${name}</span>
            <input
              aria-label={`set-${name}`} disabled={readOnly}
              className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white flex-1 font-mono disabled:opacity-60"
              value={members.join(', ')}
              onChange={e => setSetMembers(name, e.target.value)}
            />
            {!readOnly && <button aria-label={`remove-set-${name}`} onClick={() => removeSet(name)} className="px-1.5 text-xs text-gray-600 hover:text-red-400">×</button>}
          </div>
        ))}
        {Object.keys(sets).length === 0 && <div className="text-xs text-gray-600 italic">No named sets.</div>}
        {!readOnly && <AddInline ariaLabel="new-set-name" placeholder="set-name" cta="+ set" onAdd={addSet} />}
      </div>
    </div>
  )

  const predicates = decision.predicates ?? {}
  const predicatesCard = (!readOnly || Object.keys(predicates).length > 0) && (
    <div className="bg-gray-900 border border-gray-800 rounded-lg" data-testid="predicates-panel">
      <div className="px-4 py-2 border-b border-gray-800 text-xs font-semibold text-gray-400 font-mono">predicates</div>
      <div className="p-3 space-y-2">
        {Object.entries(predicates).map(([name, when]) => (
          <div key={name} className="border border-gray-800 rounded p-2" data-testid="predicate-row">
            <div className="flex items-center gap-2 mb-1.5">
              <span className="font-mono text-xs text-emerald-300 w-40">{name}</span>
              {!readOnly && <button aria-label={`remove-predicate-${name}`} onClick={() => removePredicate(name)} className="ml-auto px-1.5 text-xs text-gray-600 hover:text-red-400">×</button>}
            </div>
            <ClauseEditor
              clauses={whenToClauses(when as Record<string, TerseMatcher>)}
              readOnly={readOnly} freeForm={catalog.fields.length === 0} catalog={catalog}
              enumCandidates={enumCandidates} opsForField={opsForField}
              onClause={(ci, patch) => editPredicateClauses(name, cs => { Object.assign(cs[ci], patch); if (UNARY_OPS.has(cs[ci].op)) delete cs[ci].value })}
              onClauseValue={(ci, raw, op, field) => editPredicateClauses(name, cs => { cs[ci].value = coerceClauseValue(field, raw, op) })}
              onAddClause={() => editPredicateClauses(name, cs => cs.push({ field: catalog.fields[0]?.name ?? '', op: 'eq', value: '' }))}
              onRemoveClause={ci => editPredicateClauses(name, cs => cs.splice(ci, 1))}
            />
          </div>
        ))}
        {Object.keys(predicates).length === 0 && <div className="text-xs text-gray-600 italic">No predicates.</div>}
        {!readOnly && <AddInline ariaLabel="new-predicate-name" placeholder="predicate-name" cta="+ predicate" onAdd={addPredicate} />}
      </div>
    </div>
  )

  const passCards = decision.passes.map((pass, pi) => {
    const passZip = isZipFor(pass.for)
    const swept = !!pass.for && (passZip || Object.keys(pass.for as CartesianFor).length > 0)
    const baseFreeForm = swept || catalog.fields.length === 0
    return (
      <div key={pass.name} className="bg-gray-900 border border-gray-800 rounded-lg">
        <div className="px-4 py-2.5 border-b border-gray-800 flex items-center flex-wrap gap-2">
          <span className="font-semibold text-gray-300 text-sm font-mono">pass:</span>
          {readOnly ? (
            <span className="font-semibold text-gray-300 text-sm font-mono">{pass.name}</span>
          ) : (
            <input
              aria-label="pass-name"
              className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-sm text-white font-mono w-40"
              value={pass.name}
              onChange={e => renamePass(pi, e.target.value)}
            />
          )}
          {pass.after && <span className="text-xs text-gray-600">after {pass.after}</span>}
          {!passZip && swept && Object.entries(pass.for as CartesianFor).map(([v, vals]) => (
            <span key={v} className="flex items-center gap-1 text-xs text-purple-300 bg-purple-900/20 border border-purple-900/40 rounded px-1.5 py-0.5" data-testid="for-sweep">
              <span className="font-mono">for {v}:</span>
              <input
                aria-label={`for-${v}`} disabled={readOnly}
                className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-xs text-white font-mono w-28 disabled:opacity-60"
                value={vals.join(', ')}
                onChange={e => setForValues(pi, v, e.target.value)}
              />
              {!readOnly && <button aria-label={`remove-for-${v}`} onClick={() => removeForVar(pi, v)} className="text-purple-300/70 hover:text-red-400">×</button>}
            </span>
          ))}
          {passZip && (
            <ZipForEditor zip={pass.for as ZipFor} readOnly={readOnly} idPrefix={`pass-${pi}`}
              onCell={(row, key, raw) => setZipCell(passGet(pi), row, key, raw)}
              onAddBinding={() => addZipBinding(passGet(pi))}
              onRemoveBinding={row => removeZipBinding(passGet(pi), row)}
              onAddVar={name => addZipVar(passGet(pi), name)}
              onRemoveVar={name => removeZipVar(passGet(pi), name)} />
          )}
          {!readOnly && !passZip && <AddInline ariaLabel={`new-for-var-${pi}`} placeholder="var" cta="+ for" onAdd={name => addForVar(pi, name)} />}
          {!readOnly && !pass.for && <button aria-label={`new-zip-${pi}`} onClick={() => seedZip(passGet(pi))} className="text-xs text-gray-500 hover:text-gray-300">+ zip</button>}
          {!readOnly && (
            <div className="ml-auto flex items-center gap-1">
              <button onClick={() => addLeafRule([pi])} className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">+ rule</button>
              <button onClick={() => addScopeRule([pi])} className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">+ scope</button>
              <button aria-label={`remove-pass-${pi}`} onClick={() => removePass(pi)} className="px-1.5 py-1 text-xs text-red-400 hover:text-red-200">× pass</button>
            </div>
          )}
        </div>
        <div className="divide-y divide-gray-800/60">
          {pass.rules.map((rule, ri) => (
            <RuleNode key={(rule.id ?? 'n') + ri} node={rule} path={[pi, ri]} depth={0}
              freeForm={baseFreeForm} ctx={ctx} />
          ))}
          {pass.rules.length === 0 && <div className="px-4 py-3 text-xs text-gray-600 italic">No rules.</div>}
          {pass.default && (
            <div className="px-4 py-2 text-xs text-gray-500">
              default → <span className="font-mono text-gray-400">{JSON.stringify(pass.default)}</span>
            </div>
          )}
        </div>
      </div>
    )
  })

  const body = <>
    {setsCard}
    {predicatesCard}
    {passCards}
    {!readOnly && (
      <button onClick={addPass} className="px-3 py-1.5 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded border border-gray-700">+ pass</button>
    )}
  </>

  // Controlled mode: render only the rule-editing body. The parent (e.g. the
  // attribute editor) owns the surrounding form, header, and Save button.
  if (controlled) {
    return (
      <div className="space-y-6 text-gray-200">
        {localIssues.length > 0 && (
          <div className="bg-yellow-900/20 border border-yellow-800/50 rounded p-2 space-y-0.5" data-testid="structure-warnings">
            {localIssues.map((i, k) => (
              <div key={k} className="text-xs text-yellow-300" data-testid="structure-warning">! {i.code}: {i.message}</div>
            ))}
          </div>
        )}
        {body}
      </div>
    )
  }

  const userScenarios = library.filter(s => s.source === 'user')
  const errors = validation?.issues.filter(i => i.severity === 'error') ?? []
  const warnings = validation?.issues.filter(i => i.severity === 'warning') ?? []

  return (
    <div className={embedded ? 'text-gray-200' : 'min-h-screen bg-gray-950 text-gray-200'}>
      {embedded ? (
        <div className="flex items-center gap-3 mb-4">
          <h2 className="text-sm font-bold text-white font-mono">{ruleset}</h2>
          <span className={`text-xs px-2 py-0.5 rounded ${meta!.is_custom ? 'bg-blue-900/40 text-blue-300' : 'bg-gray-800 text-gray-500'}`}>{meta!.is_custom ? 'customised' : 'default'}</span>
          {saveMsg && <span className="text-xs text-gray-400">{saveMsg}</span>}
          {saveError && <span className="text-xs text-red-400" data-testid="save-error">{saveError}</span>}
          <div className="ml-auto flex items-center gap-2">
            <button onClick={runAnalyze} disabled={analyzing} className="px-3 py-1.5 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded disabled:opacity-50">{analyzing ? 'Analysing…' : 'Analyse'}</button>
            {!readOnly && <button onClick={quickSave} disabled={errors.length > 0} className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40">Save</button>}
          </div>
        </div>
      ) : (
        <div className="border-b border-gray-800 bg-gray-900/50">
          <div className="max-w-6xl mx-auto px-6 py-3">
            <div className="text-xs text-gray-500 mb-1">
              <Link to="/" className="hover:text-gray-300">Project</Link>
              <span className="mx-1.5">›</span>
              <Link to={`/${slug}`} className="hover:text-gray-300">{slug}</Link>
              <span className="mx-1.5">›</span>
              <Link to={`/${slug}/scenarios`} className="hover:text-gray-300">Scenarios</Link>
              <span className="mx-1.5">›</span>
              <span className="text-gray-300">{ruleset}</span>
            </div>
            <div className="flex items-center gap-3">
              <h1 className="text-xl font-bold text-white font-mono">{ruleset}</h1>
              <span className={`text-xs px-2 py-0.5 rounded ${meta!.is_custom ? 'bg-blue-900/40 text-blue-300' : 'bg-gray-800 text-gray-500'}`}>{meta!.is_custom ? 'customised' : 'default'}</span>
              <div className="ml-auto flex items-center gap-2">
                <button onClick={runAnalyze} disabled={analyzing} className="px-3 py-1.5 text-xs text-gray-300 border border-gray-700 hover:border-gray-500 rounded disabled:opacity-50">{analyzing ? 'Analysing…' : 'Analyse'}</button>
                {!readOnly && <button onClick={() => setSaveOpen(true)} className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded">Save to scenario</button>}
              </div>
            </div>
          </div>
        </div>
      )}

      <div className={embedded ? 'flex gap-6' : 'max-w-6xl mx-auto px-6 py-6 flex gap-6'}>
        <div className="flex-1 space-y-6">
          {body}
        </div>

        {/* Validation + analysis sidebar */}
        <div className="w-72 shrink-0 space-y-4">
          <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 sticky top-4">
            <div className="font-semibold text-gray-300 text-sm mb-2">Validation</div>
            {validation === null ? <div className="text-xs text-gray-600">…</div> : (
              <>
                {errors.length === 0 && warnings.length === 0 && localIssues.length === 0 && <div className="text-xs text-green-400">✓ No issues</div>}
                {errors.map((i, k) => (
                  <div key={`e${k}`} className="text-xs text-red-300 mb-1" data-testid="issue-error">⨯ {i.code}: {i.message}{i.rule ? ` [${i.rule}]` : ''}</div>
                ))}
                {warnings.map((i, k) => (
                  <div key={`w${k}`} className="text-xs text-yellow-300 mb-1" data-testid="issue-warning">! {i.code}: {i.message}{i.rule ? ` [${i.rule}]` : ''}</div>
                ))}
                {localIssues.map((i, k) => (
                  <div key={`l${k}`} className="text-xs text-yellow-300 mb-1" data-testid="structure-warning">! {i.code}: {i.message}</div>
                ))}
              </>
            )}
            {saveError && <div className="mt-3 pt-3 border-t border-gray-800 text-xs text-red-300" data-testid="save-error">Save failed: {saveError}</div>}
            {analysis && (
              <div className="mt-3 pt-3 border-t border-gray-800">
                <div className="font-semibold text-gray-300 text-sm mb-1">Unique contexts</div>
                {analysis.context_error ? (
                  <div className="text-xs text-gray-500">{analysis.context_error}</div>
                ) : analysis.contexts ? (
                  <div className="text-xs text-gray-400">
                    {analysis.contexts.n_contexts} contexts over {analysis.contexts.fields.join(', ') || '∅'}
                  </div>
                ) : null}
                {analysis.issues.map((i, k) => (
                  <div key={`a${k}`} className="text-xs text-yellow-300 mt-1">! {i.code}: {i.message}</div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {saveOpen && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setSaveOpen(false)}>
          <div className="bg-gray-900 border border-gray-700 rounded-lg p-5 w-96 space-y-3" onClick={e => e.stopPropagation()}>
            <div className="font-semibold text-white">Save ruleset to a scenario</div>
            <p className="text-xs text-gray-500">Rulesets live in the global scenario library. Pick a user scenario (or create one); apply it to a city from the library.</p>
            <select aria-label="save-target" className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white" value={saveTarget} onChange={e => setSaveTarget(e.target.value)}>
              <option value="">— pick scenario —</option>
              {userScenarios.map(s => <option key={s.name} value={s.name}>{s.name}</option>)}
              <option value="__new__">+ new scenario…</option>
            </select>
            {saveTarget === '__new__' && (
              <input aria-label="new-scenario-name" className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-sm text-white font-mono" placeholder="scenario-name" value={newName} onChange={e => setNewName(e.target.value)} />
            )}
            {errors.length > 0 && <div className="text-xs text-red-400">Fix {errors.length} validation error(s) before saving.</div>}
            {saveError && <div className="text-xs text-red-400" data-testid="save-error">{saveError}</div>}
            {saveMsg && <div className="text-xs text-gray-400">{saveMsg}</div>}
            <div className="flex justify-end gap-2">
              <button onClick={() => setSaveOpen(false)} className="px-3 py-1.5 text-sm text-gray-400 hover:text-white">Cancel</button>
              <button onClick={doSave} disabled={!saveTarget || errors.length > 0} className="px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded disabled:opacity-40">Save</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── recursive rule-tree node (Phase 36g) ──────────────────────────────────────
//
// Callbacks are path-addressed so the same component edits a top-level rule or a
// rule nested arbitrarily deep inside scope blocks. `freeForm` propagates down: a
// rule under any `for:` sweep edits its fields as free text (placeholders like
// `<dir>` are not catalog fields).

interface NodeCtx {
  readOnly: boolean
  catalog: RuleCatalog
  predicateNames: string[]
  enumCandidates: (field: string) => (string | number | boolean)[]
  opsForField: (field: string) => string[]
  coerceClauseValue: (field: string, raw: string, op: string) => unknown
  setClause: (path: Path, ci: number, patch: Partial<DecisionClause>) => void
  addClause: (path: Path) => void
  removeClause: (path: Path, ci: number) => void
  setSetValue: (path: Path, key: string, raw: string) => void
  toggleUse: (path: Path, name: string) => void
  addLeafRule: (cpath: Path) => void
  addScopeRule: (cpath: Path) => void
  addScopeDefault: (cpath: Path) => void
  removeRule: (path: Path) => void
  moveRule: (path: Path, dir: -1 | 1) => void
  setBlockForValues: (path: Path, v: string, raw: string) => void
  addBlockForVar: (path: Path, name: string) => void
  removeBlockForVar: (path: Path, v: string) => void
  setBlockZipCell: (path: Path, row: number, key: string, raw: string) => void
  addBlockZipBinding: (path: Path) => void
  removeBlockZipBinding: (path: Path, row: number) => void
  addBlockZipVar: (path: Path, name: string) => void
  removeBlockZipVar: (path: Path, name: string) => void
  seedBlockZip: (path: Path) => void
}

function UseSelector({ names, used, readOnly, onToggle }: {
  names: string[]; used: string[]; readOnly?: boolean; onToggle: (n: string) => void
}) {
  if (names.length === 0) return null
  return (
    <div className="flex items-center gap-1.5 flex-wrap" data-testid="use-selector">
      <span className="text-[10px] uppercase tracking-wide text-gray-600">use</span>
      {names.map(n => {
        const on = used.includes(n)
        return (
          <button key={n} aria-label={`use-${n}`} disabled={readOnly}
            onClick={() => onToggle(n)}
            className={`text-[10px] font-mono rounded px-1.5 py-0.5 border ${on ? 'bg-emerald-900/30 border-emerald-700/50 text-emerald-300' : 'bg-gray-800 border-gray-700 text-gray-500'} disabled:opacity-60`}>
            {n}
          </button>
        )
      })}
    </div>
  )
}

function RuleNode({ node, path, depth, freeForm, ctx }: {
  node: TerseRule; path: Path; depth: number; freeForm: boolean; ctx: NodeCtx
}) {
  const isScope = Array.isArray(node.rules)
  const blockZip = isZipFor(node.for)
  const childFreeForm = freeForm || blockZip || Object.keys((node.for as CartesianFor) ?? {}).length > 0
  const used = usedPredicates(node.when)
  const indent = depth > 0 ? { marginLeft: 12, borderLeft: '1px solid rgba(255,255,255,0.06)' } : undefined

  const reorder = !ctx.readOnly && (
    <div className="ml-auto flex gap-1">
      <button aria-label="rule-up" onClick={() => ctx.moveRule(path, -1)} className="px-1.5 text-xs text-gray-600 hover:text-white">↑</button>
      <button aria-label="rule-down" onClick={() => ctx.moveRule(path, 1)} className="px-1.5 text-xs text-gray-600 hover:text-white">↓</button>
      <button aria-label="rule-remove" onClick={() => ctx.removeRule(path)} className="px-1.5 text-xs text-red-400 hover:text-red-200">×</button>
    </div>
  )

  if (!isScope) {
    // Leaf: a `when` (possibly empty ⇒ scope/pass default) + a `set`.
    const isDefault = !node.when || whenToClauses(node.when).length === 0
    return (
      <div className="px-4 py-3" data-testid={isDefault ? 'default-row' : 'rule-row'} style={indent}>
        <div className="flex items-center gap-2 mb-2">
          <span className="font-mono text-xs text-gray-500">{node.id ?? '(rule)'}</span>
          {isDefault && <span className="text-[10px] text-gray-500 bg-gray-800 rounded px-1 py-0.5" data-testid="default-badge">default</span>}
          {reorder}
        </div>
        <ClauseEditor
          clauses={node.when ? whenToClauses(node.when) : []}
          readOnly={ctx.readOnly} freeForm={freeForm || ctx.catalog.fields.length === 0} catalog={ctx.catalog}
          enumCandidates={ctx.enumCandidates} opsForField={ctx.opsForField}
          onClause={(ci, patch) => ctx.setClause(path, ci, patch)}
          onClauseValue={(ci, raw, op, field) => ctx.setClause(path, ci, { value: ctx.coerceClauseValue(field, raw, op) })}
          onAddClause={() => ctx.addClause(path)}
          onRemoveClause={ci => ctx.removeClause(path, ci)}
        />
        <UseSelector names={ctx.predicateNames} used={used} readOnly={ctx.readOnly} onToggle={n => ctx.toggleUse(path, n)} />
        <SetEditor set={node.set ?? {}} readOnly={ctx.readOnly} onSetValue={(k, raw) => ctx.setSetValue(path, k, raw)} />
      </div>
    )
  }

  // Scope / block node: a `when` scope (+ optional block `for:`) over child rules.
  return (
    <div className="px-4 py-3" data-testid="scope-node" style={indent}>
      <div className="flex items-center gap-2 mb-2 flex-wrap">
        <span className="text-[10px] uppercase tracking-wide text-purple-300 bg-purple-900/20 border border-purple-900/40 rounded px-1.5 py-0.5">scope</span>
        <span className="font-mono text-xs text-gray-500">{node.id ?? ''}</span>
        {!blockZip && Object.entries((node.for as CartesianFor) ?? {}).map(([v, vals]) => (
          <span key={v} className="flex items-center gap-1 text-xs text-purple-300 bg-purple-900/20 border border-purple-900/40 rounded px-1.5 py-0.5" data-testid="block-for">
            <span className="font-mono">for {v}:</span>
            <input aria-label={`block-for-${v}`} disabled={ctx.readOnly}
              className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-xs text-white font-mono w-28 disabled:opacity-60"
              value={vals.join(', ')} onChange={e => ctx.setBlockForValues(path, v, e.target.value)} />
            {!ctx.readOnly && <button aria-label={`remove-block-for-${v}`} onClick={() => ctx.removeBlockForVar(path, v)} className="text-purple-300/70 hover:text-red-400">×</button>}
          </span>
        ))}
        {blockZip && (
          <ZipForEditor zip={node.for as ZipFor} readOnly={ctx.readOnly} idPrefix={`blk-${path.join('-')}`}
            onCell={(row, key, raw) => ctx.setBlockZipCell(path, row, key, raw)}
            onAddBinding={() => ctx.addBlockZipBinding(path)}
            onRemoveBinding={row => ctx.removeBlockZipBinding(path, row)}
            onAddVar={name => ctx.addBlockZipVar(path, name)}
            onRemoveVar={name => ctx.removeBlockZipVar(path, name)} />
        )}
        {!ctx.readOnly && !blockZip && <AddInline ariaLabel={`new-block-for-${path.join('-')}`} placeholder="var" cta="+ for" onAdd={name => ctx.addBlockForVar(path, name)} />}
        {!ctx.readOnly && !node.for && <button aria-label={`new-block-zip-${path.join('-')}`} onClick={() => ctx.seedBlockZip(path)} className="text-xs text-gray-500 hover:text-gray-300">+ zip</button>}
        {reorder}
      </div>
      <div className="text-[10px] uppercase tracking-wide text-gray-600 mb-1">when (scope)</div>
      <ClauseEditor
        clauses={node.when ? whenToClauses(node.when) : []}
        readOnly={ctx.readOnly} freeForm={childFreeForm || ctx.catalog.fields.length === 0} catalog={ctx.catalog}
        enumCandidates={ctx.enumCandidates} opsForField={ctx.opsForField}
        onClause={(ci, patch) => ctx.setClause(path, ci, patch)}
        onClauseValue={(ci, raw, op, field) => ctx.setClause(path, ci, { value: ctx.coerceClauseValue(field, raw, op) })}
        onAddClause={() => ctx.addClause(path)}
        onRemoveClause={ci => ctx.removeClause(path, ci)}
      />
      <UseSelector names={ctx.predicateNames} used={used} readOnly={ctx.readOnly} onToggle={n => ctx.toggleUse(path, n)} />
      <div className="mt-2 space-y-1">
        {node.rules!.map((child, ci) => (
          <RuleNode key={(child.id ?? 'n') + ci} node={child} path={[...path, ci]} depth={depth + 1}
            freeForm={childFreeForm} ctx={ctx} />
        ))}
        {node.rules!.length === 0 && <div className="px-2 py-2 text-xs text-gray-600 italic">No child rules.</div>}
        {!ctx.readOnly && (
          <div className="flex items-center gap-1 pt-1">
            <button onClick={() => ctx.addLeafRule(path)} className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">+ rule</button>
            <button onClick={() => ctx.addScopeRule(path)} className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">+ scope</button>
            <button onClick={() => ctx.addScopeDefault(path)} className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded">+ default</button>
          </div>
        )}
      </div>
    </div>
  )
}

// ── clause + set editors (shared by leaf rules, scope headers, predicates) ─────

interface ClauseEditorProps {
  clauses: DecisionClause[]
  readOnly?: boolean
  freeForm?: boolean
  catalog: RuleCatalog
  enumCandidates: (field: string) => (string | number | boolean)[]
  opsForField: (field: string) => string[]
  onClause: (ci: number, patch: Partial<DecisionClause>) => void
  onClauseValue: (ci: number, raw: string, op: string, field: string) => void
  onAddClause: () => void
  onRemoveClause: (ci: number) => void
}

function ClauseEditor(props: ClauseEditorProps) {
  const { clauses, readOnly, freeForm, catalog, enumCandidates, opsForField, onClause, onClauseValue, onAddClause, onRemoveClause } = props
  return (
    <div className="space-y-1.5">
      <div className="text-[10px] uppercase tracking-wide text-gray-600">when</div>
      {clauses.map((c, ci) => {
        const candidates = enumCandidates(c.field)
        const showValue = !UNARY_OPS.has(c.op)
        const isList = LIST_OPS.has(c.op)
        const valStr = c.value === undefined ? '' : Array.isArray(c.value) ? c.value.join(', ') : String(c.value)
        return (
          <div key={ci} className="flex items-center gap-1.5">
            {freeForm ? (
              <input aria-label="clause-field" disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono w-44 disabled:opacity-60" value={c.field} placeholder="osm_tag" onChange={e => onClause(ci, { field: e.target.value })} />
            ) : (
              <select aria-label="clause-field" disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white font-mono w-44 disabled:opacity-60" value={c.field} onChange={e => onClause(ci, { field: e.target.value })}>
                {catalog.fields.map(f => <option key={f.name} value={f.name}>{f.name}</option>)}
                {!catalog.fields.some(f => f.name === c.field) && <option value={c.field}>{c.field}</option>}
              </select>
            )}
            <select aria-label="clause-op" disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white w-20 disabled:opacity-60" value={c.op} onChange={e => onClause(ci, { op: e.target.value })}>
              {opsForField(c.field).map(op => <option key={op} value={op}>{op}</option>)}
              {!opsForField(c.field).includes(c.op) && <option value={c.op}>{c.op}</option>}
            </select>
            {showValue && (
              candidates.length > 0 && !isList ? (
                <select aria-label="clause-value" disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white flex-1 disabled:opacity-60" value={valStr} onChange={e => onClauseValue(ci, e.target.value, c.op, c.field)}>
                  <option value="">—</option>
                  {candidates.map(v => <option key={String(v)} value={String(v)}>{String(v)}</option>)}
                  {valStr && !candidates.map(String).includes(valStr) && <option value={valStr}>{valStr}</option>}
                </select>
              ) : (
                <input aria-label="clause-value" disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white flex-1 font-mono disabled:opacity-60" value={valStr} placeholder={isList ? 'a, b, c  or  $set' : 'value'} onChange={e => onClauseValue(ci, e.target.value, c.op, c.field)} />
              )
            )}
            {!readOnly && <button aria-label="clause-remove" onClick={() => onRemoveClause(ci)} className="px-1.5 text-xs text-gray-600 hover:text-red-400">×</button>}
          </div>
        )
      })}
      {!readOnly && <button onClick={onAddClause} className="text-xs text-gray-500 hover:text-gray-300">+ clause</button>}
    </div>
  )
}

function SetEditor({ set, readOnly, onSetValue }: {
  set: Record<string, unknown>; readOnly?: boolean; onSetValue: (key: string, raw: string) => void
}) {
  return (
    <div className="space-y-1.5">
      <div className="text-[10px] uppercase tracking-wide text-gray-600 mt-2">set</div>
      {Object.entries(set).map(([key, val]) => {
        const isLookup = val !== null && typeof val === 'object' && '$lookup' in (val as object)
        return (
          <div key={key} className="flex items-center gap-1.5">
            <span className="font-mono text-xs text-gray-400 w-44">{key}</span>
            <span className="text-xs text-gray-600">=</span>
            {isLookup && <span className="text-[10px] text-cyan-300 bg-cyan-900/20 border border-cyan-900/40 rounded px-1 py-0.5" data-testid="lookup-badge">lookup</span>}
            <input aria-label={`set-${key}`} disabled={readOnly} className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs text-white flex-1 font-mono disabled:opacity-60" value={val === null || val === undefined ? '' : (typeof val === 'object' ? JSON.stringify(val) : String(val))} onChange={e => onSetValue(key, e.target.value)} />
          </div>
        )
      })}
      {Object.keys(set).length === 0 && <div className="text-xs text-gray-600 italic">No set values.</div>}
    </div>
  )
}

// ── Zip (paired) `for:` editor — a bindings table (Phase 37) ───────────────────
//
// Renders a zip `for:` as a small table: columns = the union of binding vars, one
// row per binding. Cell edits mutate that binding; add/remove a row (binding) or a
// column (var, applied across all rows). Shared by the pass header and scope nodes.

interface ZipForEditorProps {
  zip: ZipFor
  readOnly?: boolean
  idPrefix: string
  onCell: (row: number, key: string, raw: string) => void
  onAddBinding: () => void
  onRemoveBinding: (row: number) => void
  onAddVar: (name: string) => void
  onRemoveVar: (name: string) => void
}

function ZipForEditor({ zip, readOnly, idPrefix, onCell, onAddBinding, onRemoveBinding, onAddVar, onRemoveVar }: ZipForEditorProps) {
  const cols = zipColumns(zip)
  return (
    <div className="border border-purple-900/40 bg-purple-900/10 rounded p-2 my-1" data-testid="zip-for">
      <div className="flex items-center gap-2 mb-1">
        <span className="text-[10px] uppercase tracking-wide text-purple-300 font-mono">for (paired)</span>
        {!readOnly && <AddInline ariaLabel={`zip-add-var-${idPrefix}`} placeholder="var" cta="+ var" onAdd={onAddVar} />}
      </div>
      <table className="text-xs font-mono">
        <thead>
          <tr>
            {cols.map(c => (
              <th key={c} className="px-1.5 py-0.5 text-left text-purple-200 font-normal">
                {c}
                {!readOnly && <button aria-label={`zip-remove-var-${idPrefix}-${c}`} onClick={() => onRemoveVar(c)} className="ml-1 text-purple-300/70 hover:text-red-400">×</button>}
              </th>
            ))}
            <th />
          </tr>
        </thead>
        <tbody>
          {zip.map((b, ri) => (
            <tr key={ri} data-testid="zip-binding">
              {cols.map(c => (
                <td key={c} className="px-1 py-0.5">
                  <input aria-label={`zip-cell-${idPrefix}-${ri}-${c}`} disabled={readOnly}
                    className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-xs text-white font-mono w-24 disabled:opacity-60"
                    value={String(b[c] ?? '')} onChange={e => onCell(ri, c, e.target.value)} />
                </td>
              ))}
              <td className="px-1">
                {!readOnly && <button aria-label={`zip-remove-binding-${idPrefix}-${ri}`} onClick={() => onRemoveBinding(ri)} className="text-gray-600 hover:text-red-400">×</button>}
              </td>
            </tr>
          ))}
          {zip.length === 0 && <tr><td className="px-1 py-0.5 text-[11px] text-gray-600 italic">no bindings</td></tr>}
        </tbody>
      </table>
      {!readOnly && <button onClick={onAddBinding} className="mt-1 text-xs text-gray-500 hover:text-gray-300">+ binding</button>}
    </div>
  )
}

// ── Inline "type a name + add" control (sweep vars, named sets, predicates) ────

interface AddInlineProps {
  ariaLabel: string
  placeholder: string
  cta: string
  onAdd: (value: string) => void
}

function AddInline({ ariaLabel, placeholder, cta, onAdd }: AddInlineProps) {
  const [value, setValue] = useState('')
  function submit() {
    const v = value.trim()
    if (!v) return
    onAdd(v)
    setValue('')
  }
  return (
    <span className="flex items-center gap-1">
      <input
        aria-label={ariaLabel}
        className="bg-gray-800 border border-gray-700 rounded px-1.5 py-0.5 text-xs text-white font-mono w-24"
        placeholder={placeholder}
        value={value}
        onChange={e => setValue(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); submit() } }}
      />
      <button onClick={submit} className="text-xs text-gray-500 hover:text-gray-300 whitespace-nowrap">{cta}</button>
    </span>
  )
}
