import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import ReactFlow, { Background, Controls } from 'reactflow'
import 'reactflow/dist/style.css'
import { AlertTriangle, ArrowLeft, ArrowRight, FlaskConical, Pencil, PieChart, TrendingDown, TrendingUp } from 'lucide-react'
import { useApi } from '../lib/useApi'
import { clearApiCache, getHops, getScenario, recordAction, runReplay } from '../lib/api'
import { getBestCoalition } from '../lib/attributionApi'
import { limitsBody } from '../lib/history'
import { fullGraphLimits } from '../lib/flow'
import { useSelectedCase, usePersistentState } from '../lib/SelectedCaseContext'
import Card from '../components/Card'
import AnimatedNumber from '../components/AnimatedNumber'
import StatusBadge from '../components/StatusBadge'
import EventNode from '../components/graph/EventNode'
import ReplayTraceCard from '../components/ReplayTraceCard'
import PropagationReport from '../components/PropagationReport'
import RefreshButton from '../components/RefreshButton'
import { LoadingState, ErrorState } from '../components/StatusStates'
import { layoutGraph } from '../lib/graphLayout'
import { useGraphBuild } from '../lib/useGraphBuild'
import { buildNodeStatus, badgeStatus, correctionLabel } from '../lib/verdict'
import {
  attributionPath, buildFlow, direction, editPath, formatPrecise, formatSigned, nodeEffects, orderLabel, parseScenarioParams, scenarioPath,
} from '../lib/scenario'

const NODE_TYPES = { event: EventNode }

const LEGEND = [
  { label: 'applied in this swap', color: '#1a7f4c' },
  { label: 'cascaded (changed, not in the swap)', color: '#92650a' },
  { label: 'unchanged', color: '#c2cad2' },
  { label: 'target', color: '#2a9d8f' },
]
// shown while the step-through plays: the propagation overlay
const FLOW_LEGEND = [
  { label: 'being applied now', color: '#1a7f4c' },
  { label: 'applied earlier', color: '#9ad1b1' },
  { label: 'queued', color: '#7aa88d' },
  { label: 'dependent left out of date (Δ)', color: '#d97706' },
]

// "Run change" lands here: the corrected case for one set of corrections (usually an order-sensitive
// pair), set against the previous case. Everything comes from GET /api/cases/{id}/scenario.
export default function Scenario() {
  const [params, setParams] = useSearchParams()
  const { selectedCaseId } = useSelectedCase()
  const { caseId: paramCase, subset, order, limits: urlLimits } = parseScenarioParams(params)
  const caseId = paramCase || null
  const subsetKey = subset.join(',')
  const orderKey = order.join(',')
  const [traceNode, setTraceNode] = useState(null)
  const [selectedNode, setSelectedNode] = useState(null)
  const [showBestCoalition, setShowBestCoalition] = useState(false)
  const [coalitionBudget, setCoalitionBudget] = useState('3')
  // The change you last ran is remembered, so the sidebar's "Swap Scenario" reopens it instead of
  // asking you to pick again.
  const [last, setLast] = usePersistentState('scenario:last', null) // { caseId, subset, order }
  const [watched, setWatched] = usePersistentState('scenario:watched', null) // key of the change whose animation has played
  const navigate = useNavigate()
  const hasParams = !!caseId && subset.length > 0
  // Refresh: forget the remembered change and every cached response, and go back to the empty page, so the
  // old change stops reopening from the sidebar. Also the way out if the remembered change no longer loads.
  const handleRefresh = () => {
    clearApiCache()
    setLast(null)
    setTraceNode(null)
    setSelectedNode(null)
    navigate('/scenario', { replace: true })
  }
  const refreshRow = (
    <div className="mb-3 flex justify-end">
      <RefreshButton onClick={handleRefresh} />
    </div>
  )
  useEffect(() => {
    if (hasParams) setLast({ caseId, subset, order, limits: urlLimits })
  }, [caseId, subsetKey, orderKey, JSON.stringify(urlLimits)]) // eslint-disable-line react-hooks/exhaustive-deps

  // the candidate set the console used travels in the address; an old link without it shows the WHOLE graph
  const hopsApi = useApi(useCallback(() => (caseId && !urlLimits ? getHops(caseId) : Promise.resolve(null)), [caseId, !!urlLimits]), [caseId, !!urlLimits]) // eslint-disable-line react-hooks/exhaustive-deps
  const limits = urlLimits || (hopsApi.data ? fullGraphLimits(hopsApi.data) : null)
  const limKey = limits ? `${limits.maxHops}/${limits.minEvents}/${limits.maxEvents}` : ''
  const scenarioApi = useApi(
    useCallback(() => (caseId && subset.length && limits ? getScenario(caseId, subset, order, limits) : Promise.resolve(null)), [caseId, subsetKey, orderKey, limKey]), // eslint-disable-line react-hooks/exhaustive-deps
    [caseId, subsetKey, orderKey, limKey]
  )
  const replayApi = useApi(
    useCallback(() => (caseId && subset.length && limits ? runReplay(caseId, limits) : Promise.resolve(null)), [caseId, subsetKey, limKey]), // eslint-disable-line react-hooks/exhaustive-deps
    [caseId, subsetKey, limKey]
  )
  const isBlockedScenario = !!scenarioApi.data?.exploratory
  const bestApi = useApi(
    useCallback(
      () => (showBestCoalition && !isBlockedScenario && caseId && limits ? getBestCoalition(caseId, coalitionBudget, limits) : Promise.resolve(null)),
      [showBestCoalition, isBlockedScenario, caseId, coalitionBudget, limKey] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [showBestCoalition, isBlockedScenario, caseId, coalitionBudget, limKey]
  )
  const bestCoalitionIds = useMemo(
    () => (showBestCoalition && !isBlockedScenario && bestApi.data?.status === 'optimal' ? bestApi.data.best?.members ?? null : null),
    [showBestCoalition, isBlockedScenario, bestApi.data]
  )

  const s = scenarioApi.data
  // each order the user opens is an action in their history (the server ignores an exact repeat)
  useEffect(() => {
    if (s && limits) recordAction({ kind: 'swap', case_id: caseId, subset, order: s.selected_order, limits: limitsBody(limits) })
  }, [s]) // eslint-disable-line react-hooks/exhaustive-deps
  const replay = replayApi.data
  const effects = nodeEffects(s)
  const nodeStatus = useMemo(() => buildNodeStatus(replay), [replay])
  const targetId = replay?.replay_graph?.nodes?.find((n) => n.is_target)?.id ?? null
  const flow = useMemo(() => buildFlow(s?.influence, traceNode, targetId), [s, traceNode, targetId])
  const laid = useMemo(
    () => layoutGraph(replay?.replay_graph, null, nodeStatus, effects, flow, bestCoalitionIds),
    [replay, nodeStatus, effects, flow, bestCoalitionIds] // eslint-disable-line react-hooks/exhaustive-deps
  )
  // the graph builds itself node by node whenever a new change (case, events or order) opens
  const graph = useGraphBuild({ nodes: laid.nodes, edges: laid.edges, runKey: s && replay ? `|${subsetKey}|${orderKey}` : null })
  const { nodes, edges } = graph

  if (!hasParams && last) return <Navigate replace to={scenarioPath(last.caseId, last.subset, last.order, last.limits)} />
  if (!hasParams) {
    return (
      <Card>
        <div className="flex flex-col items-start gap-3">
          <div className="flex w-full items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[15px] font-bold text-[#101828]">
              <FlaskConical size={17} /> Swap Scenario
            </div>
            <RefreshButton onClick={handleRefresh} />
          </div>
          <p className="max-w-xl text-[13px] leading-relaxed text-[#5c6b7a]">
            No change selected yet. Open a benchmark case in the Replay Console, choose one or more pairs in the{' '}
            <b>Pairs</b> tab and press <b>Run change</b>. This page then shows each order on the recorded values, step by step, with the new total and
            realised loss against the original graph.
          </p>
          <Link to="/replay-console" className="rs-btn rs-btn-primary rs-press group">
            Go to Replay Console <ArrowRight size={14} className="transition-transform duration-300 ease-out group-hover:translate-x-1" />
          </Link>
          {selectedCaseId && <span className="text-[11.5px] text-[#667585]">Selected case: {selectedCaseId}</span>}
        </div>
      </Card>
    )
  }

  if (scenarioApi.loading || replayApi.loading || (!limits && !hopsApi.error))
    return (
      <div>
        {refreshRow}
        <LoadingState label="Running the change…" />
      </div>
    )
  if (scenarioApi.error)
    return (
      <div>
        {refreshRow}
        <ErrorState error={scenarioApi.error} onRetry={scenarioApi.refetch} />
      </div>
    )
  if (!s) return null

  const sel = s.selected
  const badge = badgeStatus(s.subset_verdict)
  const eventLookup = {}
  replay?.replay_graph?.nodes?.forEach((n) => { eventLookup[n.id] = n.activity })
  const label = (id) => {
    const c = correctionLabel(nodeStatus?.[id]?.correction)
    return c ? `${id} (${c})` : id
  }
  const pickOrder = (o) => setParams(new URLSearchParams(scenarioPath(caseId, subset, o, limits).split('?')[1]))
  const nodeInfo = selectedNode && effects?.[selectedNode.id]

  return (
    <div className="rs-stagger flex flex-col gap-4">
      {/* Header: what was changed, and which order */}
      <Card className="!p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <FlaskConical size={16} className="text-teal-500" />
              <span className="text-[15px] font-bold text-[#101828]">{caseId}</span>
              <span className="text-[#c2cad2]">·</span>
              <span className="font-mono text-[13px] font-semibold">
                swap {s.subset.map(label).join(' + ')}
              </span>
              {badge && <StatusBadge status={badge} />}
            </div>
            <div className="mt-1 text-[12px] text-[#667585]">
              {s.subset.length} events · {s.legit_order_count} possible order{s.legit_order_count === 1 ? '' : 's'} · policy {s.policy_version} ·
              compared with the case as recorded
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link to="/replay-console" className="group inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-semibold text-teal-600 hover:bg-teal-500/10">
              <ArrowLeft size={13} className="transition-transform duration-300 ease-out group-hover:-translate-x-0.5" /> back to Pairs
            </Link>
            <RefreshButton onClick={handleRefresh} />
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="text-[11.5px] font-semibold text-[#5c6b7a]">
            {s.legit_order_count > s.orders.length ? 'Distinct outcomes (one example order each):' : 'Order applied:'}
          </span>
          {s.orders.map((o) => {
            const on = o.contains_selected
            return (
              <button
                key={o.order.join(',')}
                onClick={() => pickOrder(o.order)}
                title={o.order_count > 1 ? `${o.order_count} legitimate orders give this total` : undefined}
                aria-pressed={on}
                className={`flex items-center gap-1.5 rounded-xl border px-3 py-1.5 font-mono text-[12px] font-semibold ${
                  on ? 'border-navy-900 bg-navy-900 text-white shadow-[0_6px_14px_-6px_rgba(13,27,41,0.6)]' : 'border-[#dfe4e9] bg-white text-[#101828] hover:border-[#cbd3da] hover:bg-[#e6ebf0]'
                }`}
              >
                {on ? orderLabel(s.selected_order) : orderLabel(o.order)}
                {o.order_count > 1 && (
                  <span className={`rounded px-1 font-sans text-[10px] font-semibold ${on ? 'bg-white/20' : 'bg-[#eef1f4] text-[#5c6b7a]'}`}>
                    ×{o.order_count}
                  </span>
                )}
                {o.authoritative && (
                  <span className={`rounded px-1 text-[10px] font-sans font-semibold ${on ? 'bg-white/20' : 'bg-status-passBg text-status-pass'}`}>
                    policy order
                  </span>
                )}
              </button>
            )
          })}
          {/* Attribution for whichever order is selected (official for the policy order, what-if otherwise), and the edit page */}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Link
              to={attributionPath(caseId, s.selected_order, limits, scenarioPath(caseId, subset, s.selected_order, limits))}
              data-testid="show-attribution"
              title={sel.authoritative || s.orders_agree ? 'Official attribution for this order' : 'What-if attribution for this order, next to the official one'}
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-500 px-3.5 py-2 text-[12.5px] font-bold text-white shadow-[0_6px_14px_-8px_rgba(42,157,143,0.9)] hover:bg-teal-600"
            >
              <PieChart size={14} /> Show attribution
              <span className="rounded bg-white/20 px-1.5 font-mono text-[10.5px]">{orderLabel(s.selected_order)}</span>
            </Link>
            <Link
              to={editPath(caseId, { swap: s.selected_order, limits })}
              data-testid="edit-available"
              title="Edit available: change any value in this case on the Edit Scenario page"
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-400/50 bg-indigo-50 px-3 py-2 text-[12.5px] font-bold text-indigo-700 hover:bg-indigo-100"
            >
              <Pencil size={14} /> Edit available
            </Link>
          </div>
        </div>

        {s.exploratory && (
          <div className="mt-3 flex items-start gap-2 rounded-lg bg-status-blockedBg px-3 py-2 text-[12px] leading-snug text-status-blocked">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" />
            <span>
              {s.note}{' '}
              {s.orders_agree ? (
                <>
                  Swapping the recorded values happens to give one total, but once the values are corrected the orders differ by{' '}
                  <b className="font-mono">{formatPrecise(s.verdict_spread)}</b>. Even a difference below one cent counts.
                </>
              ) : (
                <>
                  The orders differ by <b className="font-mono">{formatPrecise(s.order_spread)}</b>.
                </>
              )}
            </span>
          </div>
        )}
        {s.groups_truncated && (
          <div className="mt-2 text-[11px] text-[#667585]">
            {s.order_groups_total} distinct outcomes exist; the {s.orders.length} most common are listed.
          </div>
        )}
        {!s.exploratory && !s.orders_agree && !sel.authoritative && (
          <div className="mt-3 rounded-lg bg-status-orderedBg px-3 py-2 text-[12px] text-status-ordered">
            You are viewing a swapped order. The policy applies{' '}
            <b className="font-mono">{orderLabel(s.authoritative_order)}</b>; that is the outcome the verdict stands behind.
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex flex-col gap-4">
          {/* New vs previous */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Stat
              title="Total"
              now={sel.net}
              was={s.baseline.net}
              delta={sel.delta_net}
              goodWhen="up"
              foot={`compliant total ${formatPrecise(s.baseline.compliant_net)} · ${
                sel.reaches_compliant_net ? 'reached' : `${formatPrecise(Math.abs(Number(sel.gap_to_compliant)))} short`
              }`}
            />
            <Stat
              title="Realised loss"
              now={sel.loss}
              was={s.baseline.loss}
              delta={sel.delta_loss}
              goodWhen="down"
              foot={s.exploratory ? 'exploratory — not an authoritative loss' : 'loss after this change'}
            />
            <Card className="!p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[#667585]">Loss removed by this order</div>
              <div className="mt-1.5 font-mono text-[22px] font-extrabold tracking-[-0.02em] text-[#101828]">
                <AnimatedNumber value={sel.value} from={0} format={formatPrecise} ms={Number(sel.value) === 0 ? 0 : 900} />
              </div>
              <div className="mt-1 text-[11.5px] text-[#5c6b7a]">
                v({s.subset.join(', ')}) = previous loss − new loss
                {s.exploratory ? ' (exploratory)' : ''}
              </div>
            </Card>
          </div>

          {/* Corrected graph */}
          <Card className="!p-0 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 border-b border-[#e2e6ea] px-5 py-2.5">
              <div className="text-[14px] font-bold">
                Graph after this order
                <span className="ml-2 text-[11px] font-normal text-[#667585]">
                  columns = hops (furthest on the left){flow ? ' · press Play to follow the change' : ''}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                {(flow ? FLOW_LEGEND : LEGEND).map((l) => (
                  <div key={l.label} className="flex items-center gap-1.5 text-[11.5px] text-[#5c6b7a]">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: l.color }} />
                    {l.label}
                  </div>
                ))}
                {bestCoalitionIds && (
                  <div className="flex items-center gap-1.5 text-[11.5px] font-semibold text-[#4f46e5]">
                    <span className="h-2.5 w-2.5 rounded-sm border-2 border-dashed border-[#4f46e5]" />
                    selected corrections (not an execution order, not a swap)
                  </div>
                )}
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#eef1f4] bg-[#f8fafc] px-5 py-2 text-[11.5px]">
              <label className={`inline-flex items-center gap-2 font-semibold ${s.exploratory ? 'cursor-not-allowed text-[#94a3b8]' : 'cursor-pointer text-[#344054]'}`}>
                <input
                  type="checkbox"
                  disabled={!!s.exploratory}
                  checked={!s.exploratory && showBestCoalition}
                  onChange={(e) => setShowBestCoalition(e.target.checked)}
                />
                Show which corrections to fix first (best coalition)
              </label>
              <div className="flex flex-wrap items-center gap-2">
                {s.exploratory ? (
                  <span className="font-semibold text-status-blocked">Unavailable for BLOCKED cases (attribution withheld).</span>
                ) : (
                  <>
                    {showBestCoalition && (
                      <>
                        <span className="text-[#5c6b7a]">Budget</span>
                        <input
                          type="text"
                          aria-label="Best coalition budget"
                          value={coalitionBudget}
                          onChange={(e) => setCoalitionBudget(e.target.value)}
                          className="rs-input w-16 !py-0.5 font-mono text-[11.5px]"
                        />
                        {bestApi.error && (
                          <span className="text-status-blocked" title={bestApi.error.message}>
                            best-coalition unavailable
                          </span>
                        )}
                        {!bestApi.error && bestApi.data?.using_placeholder_uniform_costs && (
                          <span className="rounded bg-status-orderedBg px-2 py-0.5 text-[10.5px] font-semibold text-status-ordered">
                            placeholder uniform costs
                          </span>
                        )}
                        {!bestApi.error && bestApi.data?.status === 'withheld' && (
                          <span className="text-status-blocked">withheld (BLOCKED)</span>
                        )}
                        {!bestApi.error && bestApi.data?.status === 'optimal' && (
                          <span className="font-mono text-[#4f46e5]">
                            selected: {bestApi.data.best?.label || '∅'}
                          </span>
                        )}
                      </>
                    )}
                    <span className="text-[#667585]">Ringed: the corrections worth fixing within the budget.</span>
                  </>
                )}
              </div>
            </div>
            <div ref={graph.wrapRef} className={`rs-stage relative !rounded-none ${graph.building ? 'is-building' : ''}`} style={{ height: 'clamp(380px, calc(100vh - 330px), 620px)' }}>
              {replay?.replay_graph ? (
                <>
                  <ReactFlow
                    key={`${caseId}-${subsetKey}-${nodes.length}`}
                    nodes={nodes}
                    edges={edges}
                    nodeTypes={NODE_TYPES}
                    onNodeClick={(_e, node) => setSelectedNode(node.data.node)}
                    onInit={graph.onInit}
                    fitView
                    fitViewOptions={graph.fitViewOptions}
                    minZoom={0.05}
                    maxZoom={1.5}
                    proOptions={{ hideAttribution: true }}
                  >
                    <Background color="#cfd8e0" gap={22} />
                    <Controls showInteractive={false} />
                  </ReactFlow>
                  {graph.building && (
                    <>
                      <div aria-hidden="true" className="rs-scan pointer-events-none absolute inset-0 z-[5]" />
                      <div className="rs-legend-in pointer-events-none absolute left-4 top-3 z-10 flex items-center gap-2 rounded-full bg-navy-950/85 px-3 py-1.5 font-mono text-[11px] font-semibold text-teal-200 shadow-lg backdrop-blur">
                        <span className="rs-live-dot h-1.5 w-1.5 rounded-full bg-teal-400" />
                        building the changed graph · {Math.round(graph.progress * 100)}%
                      </div>
                    </>
                  )}
                </>
              ) : (
                <div className="flex h-full items-center justify-center text-[13px] text-[#667585]">
                  {replayApi.error ? replayApi.error.message : 'Graph unavailable.'}
                </div>
              )}
            </div>
            <div className="border-t border-[#e2e6ea] px-5 py-2.5 text-[12.5px]">
              {!selectedNode ? (
                <span className="text-[#667585]">
                  {flow
                    ? `Step ${flow.step + 1}: the green pulsing node is being applied; amber nodes are the dependents that differ because of the order, with the amount.`
                    : 'Click an event to see what the change did to it, or press Play on the right to watch the change travel through the graph.'}
                </span>
              ) : (
                <div>
                  <span className="font-semibold text-[#101828]">{selectedNode.id}</span>
                  <span className="text-[#667585]"> · {selectedNode.activity} · </span>
                  <span className="text-[#5c6b7a]">
                    {nodeInfo?.role === 'corrected' ? `applied at step ${nodeInfo.step}` : nodeInfo?.role ?? 'target'}
                  </span>
                  {nodeInfo?.changes?.length > 0 ? (
                    <ul className="mt-1 font-mono text-[11.5px] text-[#5c6b7a]">
                      {nodeInfo.changes.map((c) => (
                        <li key={c.field}>
                          {c.field}: {formatPrecise(c.before)} → <b className="text-[#101828]">{formatPrecise(c.after)}</b>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-[#667585]"> · same as posted</span>
                  )}
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Right column */}
        <div className="flex flex-col gap-4 lg:sticky lg:top-[calc(var(--nav-h)+4px)] lg:max-h-[calc(100vh-var(--nav-h)-1.5rem)] lg:self-start lg:overflow-y-auto lg:pr-1 lg:[--sticky-top:0px]">
          <ReplayTraceCard
            key={orderKey + subsetKey}
            replay={sel}
            nodeStatus={nodeStatus}
            title="How the change builds the new total"
            authoritativeNote="Recorded values applied in the policy order."
            nonAuthoritativeNote="Recorded values applied in this order. It is not authoritative for the verdict — shown for comparison only."
            onStepNode={setTraceNode}
            autoPlayKey={watched === caseId + orderKey + subsetKey ? null : caseId + orderKey + subsetKey}
            onAutoPlayEnd={() => setWatched(caseId + orderKey + subsetKey)}
          />

          <Card>
            <div className="mb-1 text-[13px] font-bold text-[#101828]">Order comparison</div>
            <p className="mb-2 text-[11.5px] leading-relaxed text-[#667585]">
              {s.orders_agree
                ? `All ${s.legit_order_count} legitimate order${s.legit_order_count === 1 ? '' : 's'} give the same total.`
                : `${s.legit_order_count} legitimate orders give ${s.order_groups_total} distinct totals, spread over ${formatPrecise(
                    s.order_spread
                  )}.`}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-[11.5px]">
                <thead>
                  <tr className="text-left text-[10.5px] uppercase tracking-wide text-[#667585]">
                    <th className="pb-1 pr-2 font-semibold">Order</th>
                    <th className="pb-1 pr-2 text-right font-semibold">Total</th>
                    <th className="pb-1 text-right font-semibold">Loss</th>
                  </tr>
                </thead>
                <tbody className="rs-rows font-mono">
                  {s.orders.map((o) => (
                    <tr key={o.order.join(',')} className={`border-t border-[#eef1f4] align-top ${o.contains_selected ? 'bg-teal-500/[0.06]' : ''}`}>
                      <td className="py-1.5 pl-2 pr-2">
                        {orderLabel(o.order)}
                        {o.order_count > 1 && (
                          <div className="font-sans text-[10px] text-[#667585]">
                            +{o.order_count - 1} more order{o.order_count - 1 === 1 ? '' : 's'}, same total
                          </div>
                        )}
                        {o.authoritative && <div className="font-sans text-[10px] font-semibold text-status-pass">policy order</div>}
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        {formatPrecise(o.net)}
                        <div className="text-[10px] text-[#667585]">{formatSigned(o.delta_net)}</div>
                      </td>
                      <td className="py-1.5 text-right">
                        {formatPrecise(o.loss)}
                        <div className="text-[10px] text-[#667585]">{formatSigned(o.delta_loss)}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[10.5px] text-[#667585]">Small figures under each value are the change against the previous case.</p>
          </Card>
        </div>
      </div>

      <PropagationReport scenario={s} caseId={caseId} onFocusNode={setTraceNode} />
      <Card className="!p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Pencil size={17} /></span>
            <div>
              <div className="text-[14px] font-bold text-[#101828]">Want to change a value too?</div>
              <div className="text-[12.5px] text-[#5c6b7a]">Edit any node of this case (not only the swapped ones) and see the whole graph and result on its own page.</div>
            </div>
          </div>
          <Link to={editPath(caseId, { swap: s.selected_order, limits })} className="rs-btn rs-btn-primary rs-btn-sm"><Pencil size={13} /> Open Edit Scenario</Link>
        </div>
      </Card>
    </div>
  )
}

function Stat({ title, now, was, delta, goodWhen, foot }) {
  const dir = direction(delta)
  const good = dir === 'flat' ? null : (dir === 'up') === (goodWhen === 'up')
  const Icon = dir === 'down' ? TrendingDown : TrendingUp
  return (
    <Card className="!p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-[#667585]">{title}</div>
      <div className="mt-1.5 flex items-center gap-2 font-mono text-[12px] text-[#667585]">
        <span className="line-through decoration-[#b9c2cb]">{formatPrecise(was)}</span>
        <ArrowRight size={12} />
      </div>
      {/* the figure counts from the previous case to this one */}
      <div className="font-mono text-[22px] font-extrabold tracking-[-0.02em] text-[#101828]">
        <AnimatedNumber value={now} from={was} format={formatPrecise} ms={dir === 'flat' ? 0 : 900} />
      </div>
      <div className={`mt-1.5 inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[12px] font-bold ${good === null ? 'bg-[#eef1f4] text-[#5c6b7a]' : good ? 'bg-status-passBg text-status-pass' : 'bg-status-blockedBg text-status-blocked'}`}>
        {dir !== 'flat' && <Icon size={13} />}
        {formatSigned(delta)} vs previous
      </div>
      <div className="mt-2 text-[11px] leading-snug text-[#667585]">{foot}</div>
    </Card>
  )
}
