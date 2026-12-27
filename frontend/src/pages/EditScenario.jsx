import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import ReactFlow, { Background, Controls } from 'reactflow'
import 'reactflow/dist/style.css'
import { ArrowRight, CheckCircle2, Info, Loader2, Pencil, PieChart, RotateCcw, Shuffle, Undo2, X } from 'lucide-react'
import { useApi } from '../lib/useApi'
import { getAnalysis, getCases, getHops, postChange, recordAction, runReplay } from '../lib/api'
import { limitsBody } from '../lib/history'
import { fullGraphLimits } from '../lib/flow'
import { SEQUENCE_LABEL, cleanEdits, fieldLabel, toggleSwap } from '../lib/ledger'
import { attributionPath, editPath, formatPrecise, formatSigned, orderLabel } from '../lib/scenario'
import { layoutGraph } from '../lib/graphLayout'
import { useSelectedCase } from '../lib/SelectedCaseContext'
import Card from '../components/Card'
import ChangeExplanation, { shownCauses } from '../components/ChangeExplanation'
import EventNode from '../components/graph/EventNode'
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates'

const NODE_TYPES = { event: EventNode }
const ROUNDING_MODES = ['ROUND_HALF_UP', 'ROUND_HALF_EVEN', 'ROUND_DOWN']
// what an edit on a node that is not an input event means
const NODE_NOTE = {
  reference: 'The price, quantity and FX rate this invoice was billed with. The contract itself stays as agreed, so billing something else shows up as loss.',
  total: 'The invoice total is worked out from the other nodes. Typing one here posts the difference as a manual amount.',
}
const LEGEND = [
  { label: 'you edited it', color: '#1a7f4c' },
  { label: 'changed as a result', color: '#92650a' },
  { label: 'not changed', color: '#c2cad2' },
]

const num = (v) => Number(v)
const sameValue = (a, b) => (Number.isFinite(num(a)) && Number.isFinite(num(b)) ? num(a) === num(b) : String(a) === String(b))

// Edit Scenario: change ANY value of a case (every node with an input), optionally run some posted amounts in an
// order you pick, press Run once, and see the whole graph and every value the change moved.
export default function EditScenario() {
  const [params, setParams] = useSearchParams()
  const { selectedCaseId, setSelectedCaseId } = useSelectedCase()
  const caseId = params.get('case') || selectedCaseId || null
  const urlLimits = params.get('max_hops')
    ? { maxHops: Number(params.get('max_hops')), minEvents: Number(params.get('min_events') ?? 3), maxEvents: params.get('max_events') ? Number(params.get('max_events')) : null }
    : null

  const casesApi = useApi(useCallback(() => getCases(), []), [])
  const cases = casesApi.data?.cases || []
  useEffect(() => {
    if (!caseId && cases.length) setParams({ case: cases[0].case_id }, { replace: true })
    if (caseId && caseId !== selectedCaseId) setSelectedCaseId(caseId)
  }, [caseId, cases.length]) // eslint-disable-line react-hooks/exhaustive-deps

  const hopsApi = useApi(useCallback(() => (caseId && !urlLimits ? getHops(caseId) : Promise.resolve(null)), [caseId, !!urlLimits]), [caseId, !!urlLimits]) // eslint-disable-line react-hooks/exhaustive-deps
  const limits = urlLimits || (hopsApi.data ? fullGraphLimits(hopsApi.data) : null)
  const limKey = limits ? `${limits.maxHops}/${limits.minEvents}/${limits.maxEvents}` : ''
  const analysisApi = useApi(useCallback(() => (caseId && limits ? getAnalysis(caseId, limits) : Promise.resolve(null)), [caseId, limKey]), [caseId, limKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const replayApi = useApi(useCallback(() => (caseId && limits ? runReplay(caseId, limits) : Promise.resolve(null)), [caseId, limKey]), [caseId, limKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const analysis = analysisApi.data
  const extra = analysis?.editable_extra
  const base = useMemo(() => ({ ...(analysis?.editable || {}), ...(extra || {}) }), [analysis, extra])
  const nodes = useMemo(() => [
    ...(analysis?.nodes || []),
    // the contract terms and the invoice total hold money values too, although no input event owns them
    ...Object.entries(extra || {}).map(([id, f]) => (id === 'REF'
      ? { node_id: id, activity: 'Case reference', role: 'reference', editable_fields: Object.keys(f) }
      : { node_id: id, activity: 'Post Invoice', role: 'total', editable_fields: Object.keys(f) })),
  ], [analysis, extra])
  const posted = (analysis?.posted_nodes || nodes.filter((n) => n.role === 'posted').map((n) => n.node_id))

  const urlSwap = (params.get('swap') || '').split(',').filter(Boolean)
  const [vals, setVals] = useState({})
  const [swap, setSwap] = useState(urlSwap)
  const [sequence, setSequence] = useState('both')
  const [focus, setFocus] = useState(params.get('node'))
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const [runView, setRunView] = useState(0)
  useEffect(() => {
    setVals({}); setRes(null); setErr(null); setRunView(0)
    setSwap(urlSwap); setFocus(params.get('node'))
  }, [caseId, limKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const staged = useMemo(() => {
    const out = {}
    Object.entries(vals).forEach(([n, f]) => Object.entries(f).forEach(([k, v]) => {
      if (String(v).trim() !== '' && !sameValue(v, base[n]?.[k])) out[n] = { ...(out[n] || {}), [k]: String(v).trim() }
    }))
    return out
  }, [vals, base])
  const stagedList = Object.entries(staged).flatMap(([n, f]) => Object.entries(f).map(([k, v]) => ({ n, k, v })))
  const setVal = (n, k, v) => setVals((m) => ({ ...m, [n]: { ...(m[n] || {}), [k]: v } }))
  const undoVal = (n, k) => setVals((m) => { const f = { ...(m[n] || {}) }; delete f[k]; return { ...m, [n]: f } })
  const swapValid = swap.filter((p) => posted.includes(p))
  const canCompare = stagedList.length > 0 && swapValid.length > 0

  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const body = { edits: cleanEdits(staged), swap: swapValid, sequence: canCompare ? sequence : 'both' }
      const r = await postChange(caseId, body, limits)
      setRes(r); setRunView(0)
      recordAction({ kind: 'change', case_id: caseId, ...body, limits: limitsBody(limits) })
    } catch (e) { setErr(e.message); setRes(null) } finally { setBusy(false) }
  }
  const reset = () => { setVals({}); setSwap([]); setRes(null); setErr(null) }

  // graph: before a run, the node you are editing is ringed; after a run, edited nodes are green and every node the change moved is amber
  const run0 = res?.runs?.[Math.min(runView, (res?.runs?.length || 1) - 1)]
  const effects = useMemo(() => {
    if (!run0) return null
    const changed = new Set((run0.changed || []).map((c) => c.node))
    const edited = new Set([...Object.keys(res.edits || {}), ...(res.swap || [])])
    const out = {}
    ;(replayApi.data?.replay_graph?.nodes || []).forEach((n) => {
      out[n.id] = { role: edited.has(n.id) ? 'corrected' : changed.has(n.id) ? 'cascaded' : 'unchanged', step: null, changes: [], label: 'you changed it', label2: 'changed as a result' }
    })
    return out
  }, [run0, res, replayApi.data])
  const highlight = !effects && (focus || stagedList.length) ? { type: 'nodes', ids: [...new Set([focus, ...stagedList.map((s) => s.n)].filter(Boolean))] } : null
  const laid = useMemo(() => layoutGraph(replayApi.data?.replay_graph, highlight, null, effects, null), [replayApi.data, JSON.stringify(highlight), effects]) // eslint-disable-line react-hooks/exhaustive-deps

  if (casesApi.loading && !cases.length) return <LoadingState label="Loading cases…" />
  if (casesApi.error && !cases.length) return <ErrorState error={casesApi.error} onRetry={casesApi.refetch} />
  if (!cases.length) return <EmptyState label="No cases in the open event log." />
  const pickCase = (id) => setParams({ case: id })

  const loadingCase = hopsApi.loading || analysisApi.loading || replayApi.loading
  const caseErr = analysisApi.error || replayApi.error
  const editableNodes = nodes.filter((n) => n.editable_fields?.length)
  const focusNode = editableNodes.find((n) => n.node_id === focus) || null

  return (
    <div className="rs-stagger flex flex-col gap-4">
      {/* Header */}
      <Card className="!p-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Pencil size={17} /></span>
          <div className="mr-auto">
            <div className="text-[16px] font-bold text-[#101828]">Edit Scenario</div>
            <div className="text-[12.5px] text-[#5c6b7a]">Pick a node in the graph or the list, type a new value, then press <b>Run</b>.</div>
          </div>
          <label className="flex items-center gap-2 text-[12.5px] font-semibold text-[#5c6b7a]">Case
            <select value={caseId || ''} onChange={(e) => pickCase(e.target.value)} className="rs-input !w-auto !py-1.5 font-mono !text-[13px] font-bold">
              {cases.map((c) => <option key={c.case_id} value={c.case_id}>{c.case_id}</option>)}
            </select>
          </label>
          {caseId && limits && (
            <Link to={attributionPath(caseId, swapValid.length ? swapValid : null, limits, editPath(caseId, { swap: swapValid, limits }))} className="rs-btn rs-btn-quiet rs-btn-sm">
              <PieChart size={13} /> Attribution
            </Link>
          )}
        </div>
      </Card>

      {loadingCase && <LoadingState label="Loading the case…" />}
      {!loadingCase && caseErr && <ErrorState error={caseErr} onRetry={() => { analysisApi.refetch(); replayApi.refetch() }} />}

      {!loadingCase && analysis && replayApi.data && (
        <>
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_440px]">
            {/* Graph */}
            <Card className="!p-0 overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 border-b border-[#e2e6ea] px-5 py-2.5">
                <div className="text-[14px] font-bold text-[#101828]">
                  {res ? 'Graph after your change' : 'The case as recorded'}
                  <span className="ml-2 text-[11.5px] font-normal text-[#667585]">click a node to edit it</span>
                </div>
                {effects && (
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                    {LEGEND.map((l) => (
                      <span key={l.label} className="flex items-center gap-1.5 text-[11.5px] text-[#5c6b7a]"><span className="h-2.5 w-2.5 rounded-full" style={{ background: l.color }} />{l.label}</span>
                    ))}
                  </div>
                )}
              </div>
              <div style={{ height: 'clamp(420px, calc(100vh - 330px), 640px)' }}>
                <ReactFlow
                  key={`${caseId}-${limKey}-${laid.nodes.length}`}
                  nodes={laid.nodes} edges={laid.edges} nodeTypes={NODE_TYPES}
                  onNodeClick={(_, n) => setFocus(n.id)}
                  fitView fitViewOptions={{ padding: 0.2 }} minZoom={0.05} maxZoom={1.4}
                  zoomOnScroll={false} preventScrolling={false} proOptions={{ hideAttribution: true }}
                >
                  <Background color="#cfd8e0" gap={22} />
                  <Controls showInteractive={false} />
                </ReactFlow>
              </div>
            </Card>

            {/* Edit panel */}
            <Card className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="text-[15px] font-bold text-[#101828]">1. Change values</h2>
                <span className="rounded-full bg-[#eef1f4] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#5c6b7a]">{editableNodes.length} editable nodes</span>
              </div>
              {focus && !focusNode && (
                <div className="flex items-start gap-2 rounded-lg bg-[#eef1f4] px-3 py-2 text-[12.5px] text-[#344054]">
                  <Info size={14} className="mt-0.5 shrink-0" />
                  <span><b className="font-mono">{focus}</b> holds no money value in this log, so there is nothing to edit on it. Every node listed below can be edited.</span>
                </div>
              )}
              <div className="flex max-h-[520px] flex-col gap-2 overflow-y-auto pr-1" data-testid="edit-fields">
                {editableNodes.map((n) => {
                  const open = n.node_id === focus
                  const nStaged = Object.keys(staged[n.node_id] || {}).length
                  return (
                    <div key={n.node_id} className={`rounded-xl border-2 transition-colors ${open ? 'border-indigo-400 bg-indigo-50/40' : nStaged ? 'border-amber-300' : 'border-[#e2e6ea]'}`}>
                      <button type="button" onClick={() => setFocus(open ? null : n.node_id)} className="flex w-full items-center gap-2 px-3 py-2.5 text-left">
                        <span className="rounded-lg bg-[#101828] px-2 py-0.5 font-mono text-[12px] font-bold text-white">{n.node_id}</span>
                        <span className="flex-1 text-[13.5px] font-semibold text-[#101828]">{n.activity}</span>
                        {['posted', 'reference', 'total'].includes(n.role) && <span className="rounded bg-[#eef1f4] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#5c6b7a]">{{ posted: 'posted amount', reference: 'contract terms', total: 'invoice total' }[n.role]}</span>}
                        {nStaged > 0 && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">{nStaged} changed</span>}
                      </button>
                      {open && (
                        <div className="flex flex-col gap-2.5 border-t border-[#e2e6ea] px-3 pb-3 pt-2.5">
                          {NODE_NOTE[n.role] && <p className="text-[12px] text-[#5c6b7a]">{NODE_NOTE[n.role]}</p>}
                          {n.editable_fields.map((f) => {
                            const recorded = base[n.node_id]?.[f]
                            const authorised = n.inputs?.[f]
                            const value = vals[n.node_id]?.[f] ?? recorded ?? ''
                            const changed = staged[n.node_id]?.[f] !== undefined
                            return (
                              <div key={f}>
                                <label className="flex items-center justify-between gap-3">
                                  <span className="text-[13px] font-semibold text-[#344054]">{fieldLabel(f)}</span>
                                  {f === 'mode' ? (
                                    <select value={value} onChange={(e) => setVal(n.node_id, f, e.target.value)} aria-label={`${n.node_id} ${fieldLabel(f)}`}
                                      className={`rs-input !w-52 font-mono !text-[13px] font-bold ${changed ? '!border-amber-400 !bg-amber-50' : ''}`}>
                                      {ROUNDING_MODES.map((m) => <option key={m} value={m}>{m}</option>)}
                                    </select>
                                  ) : (
                                    <input value={value} onChange={(e) => setVal(n.node_id, f, e.target.value)} inputMode="decimal"
                                      aria-label={`${n.node_id} ${fieldLabel(f)}`}
                                      className={`rs-input !w-44 text-right font-mono !text-[15px] font-bold ${changed ? '!border-amber-400 !bg-amber-50' : ''}`} />
                                  )}
                                </label>
                                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-[#667585]">
                                  <span>recorded <b className="font-mono">{recorded ?? '—'}</b></span>
                                  {authorised !== undefined && !sameValue(authorised, recorded) && (
                                    <button type="button" onClick={() => setVal(n.node_id, f, authorised)} className="text-teal-700 underline-offset-2 hover:underline">
                                      use policy value <b className="font-mono">{authorised}</b>
                                    </button>
                                  )}
                                  {changed && <button type="button" onClick={() => undoVal(n.node_id, f)} className="flex items-center gap-1 text-[#5c6b7a] hover:text-[#101828]"><Undo2 size={11} /> undo</button>}
                                </div>
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>

              <div className="border-t border-[#e2e6ea] pt-3">
                <h2 className="flex items-center gap-2 text-[15px] font-bold text-[#101828]"><Shuffle size={15} /> 2. Swap order <span className="text-[12px] font-normal text-[#667585]">(optional)</span></h2>
                <p className="mt-0.5 text-[12px] text-[#5c6b7a]">Click posted amounts in the order to re-derive them. Leave empty to run your edits only.</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {posted.length === 0 && <span className="text-[12.5px] text-[#667585]">This case has no posted amounts.</span>}
                  {posted.map((p) => {
                    const i = swapValid.indexOf(p)
                    return (
                      <button key={p} type="button" onClick={() => setSwap((s) => toggleSwap(s.filter((x) => posted.includes(x)), p))}
                        className={`rounded-xl border-2 px-3 py-1.5 font-mono text-[13px] font-bold ${i >= 0 ? 'border-teal-500 bg-teal-50 text-teal-800' : 'border-[#e2e6ea] text-[#344054] hover:bg-[#e6ebf0]'}`}>
                        {i >= 0 ? `${i + 1}. ` : ''}{p}
                      </button>
                    )
                  })}
                  {swapValid.length > 0 && <button type="button" onClick={() => setSwap([])} className="flex items-center gap-1 text-[12px] text-[#5c6b7a] hover:text-[#101828]"><X size={12} /> clear</button>}
                </div>
                {canCompare ? (
                  <div className="mt-3 flex flex-col gap-1.5">
                    <span className="text-[12px] font-semibold text-[#344054]">You have edits and a swap. Which goes first?</span>
                    {Object.entries(SEQUENCE_LABEL).map(([k, label]) => (
                      <label key={k} className="flex items-center gap-2 text-[13px]"><input type="radio" name="edit-seq" checked={sequence === k} onChange={() => setSequence(k)} />{label}</label>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-[11.5px] text-[#667585]">Comparing “edit first” with “swap first” needs both an edit and a swap order.</p>
                )}
              </div>

              <div className="border-t border-[#e2e6ea] pt-3">
                <div className="mb-2 text-[12.5px] text-[#344054]" data-testid="staged">
                  {stagedList.length ? (
                    <div className="flex flex-wrap gap-1.5">
                      {stagedList.map(({ n, k, v }) => (
                        <span key={`${n}.${k}`} className="rounded-lg bg-amber-50 px-2 py-1 font-mono text-[12px] text-amber-900 ring-1 ring-amber-300">
                          {n} {fieldLabel(k).toLowerCase()}: {base[n]?.[k]} → <b>{v}</b>
                        </span>
                      ))}
                    </div>
                  ) : <span className="text-[#667585]">No values changed yet.</span>}
                </div>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={run} disabled={busy || (!stagedList.length && !swapValid.length)} data-testid="run-change"
                    className="rs-btn rs-btn-primary flex-1 justify-center !py-2.5 !text-[14px] disabled:opacity-50">
                    {busy ? <Loader2 size={15} className="animate-spin" /> : <ArrowRight size={15} />} Run
                  </button>
                  <button type="button" onClick={reset} className="rs-btn rs-btn-quiet"><RotateCcw size={13} /> Reset</button>
                </div>
                {err && <div className="mt-2 rounded-lg bg-status-blockedBg px-3 py-2 text-[12.5px] text-status-blocked">{err}</div>}
              </div>
            </Card>
          </div>

          {res && <ChangeResult res={res} runView={runView} setRunView={setRunView} totals={analysis.totals} />}
        </>
      )}
    </div>
  )
}

function ChangeResult({ res, runView, setRunView, totals }) {
  const runs = res.runs
  const r = runs[Math.min(runView, runs.length - 1)]
  const startLoss = totals?.realised_loss
  const deltaNet = Number(r.final_net) - Number(res.start_total)
  const deltaLoss = Number(r.final_loss) - Number(startLoss)
  // a short explanation fits beside the table; a long one gets the full width below it
  const longWhy = shownCauses(r.explanation).length > 3
  const summaryTone = !res.compared ? 'bg-[#eef1f4] text-[#344054]' : res.sequences_agree ? 'bg-status-passBg text-status-pass' : 'bg-status-orderedBg text-status-ordered'
  return (
    <div className="flex flex-col gap-4" data-testid="change-result">
      <div className={`flex items-start gap-2 rounded-xl px-4 py-3 text-[13.5px] font-semibold ${summaryTone}`}>
        {res.compared && res.sequences_agree ? <CheckCircle2 size={16} className="mt-0.5 shrink-0" /> : <Info size={16} className="mt-0.5 shrink-0" />}
        <span>{res.summary}</span>
      </div>

      {runs.length > 1 && (
        <div role="tablist" className="inline-flex w-fit rounded-xl border border-[#e2e6ea] bg-[#eef1f4] p-0.5 text-[13px] font-semibold">
          {runs.map((x, i) => (
            <button key={x.sequence} role="tab" aria-selected={i === runView} onClick={() => setRunView(i)}
              className={`rounded-[10px] px-4 py-1.5 ${i === runView ? 'bg-white text-[#101828] shadow-sm' : 'text-[#5c6b7a]'}`}>
              {SEQUENCE_LABEL[x.sequence]} · <span className="font-mono">{formatPrecise(x.final_net)}</span>
            </button>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <ResultStat title="Total" was={res.start_total} now={r.final_net} delta={deltaNet} foot={r.matches_compliant_total ? 'equals the compliant total' : `compliant total is ${formatPrecise(res.compliant_total)}`} />
        <ResultStat title="Realised loss" was={startLoss} now={r.final_loss} delta={deltaLoss} goodWhen="down" foot="loss against the policy's compliant total" />
        <Card className="!p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-[#667585]">Values changed</div>
          <div className="mt-1.5 font-mono text-[26px] font-extrabold text-[#101828]">{r.changed.length}</div>
          <div className="mt-1 text-[12px] text-[#5c6b7a]">across {new Set(r.changed.map((c) => c.node)).size} nodes</div>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <Card>
          <h3 className="mb-2 text-[14px] font-bold text-[#101828]">Every value that changed</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-[#e2e6ea] text-[11px] uppercase tracking-wide text-[#667585]">
                  <th className="py-2 pr-3">Node</th><th className="py-2 pr-3">Value</th><th className="py-2 pr-3 text-right">Before</th><th className="py-2 pr-3 text-right">After</th><th className="py-2 text-right">Change</th>
                </tr>
              </thead>
              <tbody>
                {r.changed.map((c) => {
                  const d = Number(c.after) - Number(c.before)
                  const edited = res.edits?.[c.node]?.[c.field] !== undefined || c.field === 'manual_difference'
                  return (
                    <tr key={`${c.node}.${c.field}`} className="border-b border-[#eef1f4]">
                      <td className="py-2 pr-3 font-mono font-bold">{c.node}{edited && <span className="ml-1.5 rounded bg-status-passBg px-1 font-sans text-[10px] font-semibold text-status-pass">you edited</span>}</td>
                      <td className="py-2 pr-3 text-[#5c6b7a]">{fieldLabel(c.field)}</td>
                      <td className="py-2 pr-3 text-right font-mono text-[#667585]">{formatPrecise(c.before)}</td>
                      <td className="py-2 pr-3 text-right font-mono font-bold">{formatPrecise(c.after)}</td>
                      <td className={`py-2 text-right font-mono ${d > 0 ? 'text-status-pass' : d < 0 ? 'text-status-blocked' : 'text-[#667585]'}`}>{Number.isFinite(d) ? formatSigned(d) : '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
        <Card>
          <h3 className="mb-2 text-[14px] font-bold text-[#101828]">Steps</h3>
          <ol className="flex flex-col gap-2">
            {r.steps.map((s, i) => (
              <li key={i} className="flex gap-2.5 text-[13px]">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#101828] text-[11px] font-bold text-white">{i + 1}</span>
                <div>
                  <div className="font-semibold text-[#101828]">{s.kind === 'swap' ? `Re-derive ${orderLabel(s.nodes)}` : `Edit ${s.nodes.join(', ')}`}</div>
                  <div className="text-[12px] text-[#5c6b7a]">
                    {s.kind === 'edit' ? `${s.recomputed.length} dependent node(s) recalculated · ` : ''}total becomes <b className="font-mono">{formatPrecise(s.net_after)}</b>
                  </div>
                </div>
              </li>
            ))}
          </ol>
          {!longWhy && r.explanation && <div className="mt-4 border-t border-[#e2e6ea] pt-4"><ChangeExplanation explanation={r.explanation} /></div>}
        </Card>
      </div>
      {longWhy && <Card><ChangeExplanation explanation={r.explanation} /></Card>}
    </div>
  )
}

function ResultStat({ title, was, now, delta, goodWhen = 'up', foot }) {
  const flat = !delta
  const good = flat ? null : (delta > 0) === (goodWhen === 'up')
  return (
    <Card className="!p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-[#667585]">{title}</div>
      <div className="mt-1.5 font-mono text-[12.5px] text-[#667585] line-through decoration-[#b9c2cb]">{formatPrecise(was)}</div>
      <div className="font-mono text-[22px] font-extrabold tracking-[-0.02em] text-[#101828]">{formatPrecise(now)}</div>
      <div className={`mt-1.5 inline-flex rounded-full px-2 py-0.5 font-mono text-[12px] font-bold ${good === null ? 'bg-[#eef1f4] text-[#5c6b7a]' : good ? 'bg-status-passBg text-status-pass' : 'bg-status-blockedBg text-status-blocked'}`}>
        {formatSigned(delta)}
      </div>
      <div className="mt-2 text-[11.5px] text-[#667585]">{foot}</div>
    </Card>
  )
}
