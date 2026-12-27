import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronRight, MousePointerClick } from 'lucide-react'
import ReactFlow, { Background, Controls } from 'reactflow'
import 'reactflow/dist/style.css'
import { useApi } from '../lib/useApi'
import { clearApiCache, getCases, getHops, runReplay } from '../lib/api'
import { fullGraphLimits } from '../lib/flow'
import { useSelectedCase, usePersistentState } from '../lib/SelectedCaseContext'
import Card from '../components/Card'
import StatusBadge from '../components/StatusBadge'
import EventNode from '../components/graph/EventNode'
import ConstraintSummaryCard from '../components/ConstraintSummaryCard'
import ConstraintExplanationList from '../components/ConstraintExplanationList'
import PaymentRoutesCard from '../components/PaymentRoutesCard'
import OrderSensitivityCard from '../components/OrderSensitivityCard'
import { LoadingState, ErrorState } from '../components/StatusStates'
import TabBar from '../components/TabBar'
import RefreshButton from '../components/RefreshButton'
import { formatDateTime } from '../lib/format'
import { computePaymentRoutes } from '../lib/paymentRoutes'
import { layoutGraph } from '../lib/graphLayout'
import { useGraphBuild } from '../lib/useGraphBuild'
import { scenarioPath, togglePair, unionEvents } from '../lib/scenario'
import { badgeStatus, buildNodeStatus, isApplicable, NODE_KIND_STYLE } from '../lib/verdict'

const NODE_TYPES = { event: EventNode }

const VERDICT_LEGEND = ['independent', 'ordered', 'blocked', 'exempt', 'context'].map((k) => ({
  label: NODE_KIND_STYLE[k].label,
  color: NODE_KIND_STYLE[k].border,
}))
const PLAIN_LEGEND = [
  { label: 'Target event', color: '#2a9d8f' },
  { label: 'Candidate event', color: '#c2cad2' },
  { label: 'Pruned parent (not connected to target)', color: '#b3261e' },
]

export default function ReplayGraph() {
  const { selectedCaseId, setSelectedCaseId } = useSelectedCase()
  const casesApi = useApi(useCallback(() => getCases(), []))
  const cases = casesApi.data?.cases || []
  const navigate = useNavigate()
  // the last result is kept in the app-level store, so coming back to this tab shows it straight away
  const [saved, setSaved] = usePersistentState('graph:result', null) // { caseId, data }
  const result = saved && saved.caseId === selectedCaseId ? saved.data : null
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [selectedNode, setSelectedNode] = useState(null)
  const [selectedConstraint, setSelectedConstraint] = useState(null)
  const [selectedRoute, setSelectedRoute] = useState(null) // { key: 'highest' | 'lowest', eventIds }
  const [reloadTick, setReloadTick] = useState(0)
  const [selectedPairs, setSelectedPairs] = useState([]) // order-sensitive pairs {a, b, ...}, one or several

  useEffect(() => {
    if (!selectedCaseId && cases.length) setSelectedCaseId(cases[0].case_id)
  }, [cases, selectedCaseId, setSelectedCaseId])

  useEffect(() => {
    if (!selectedCaseId) return undefined
    if (saved && saved.caseId === selectedCaseId) return undefined // already have it: no second run
    let cancelled = false
    setLoading(true)
    setError(null)
    setSelectedNode(null)
    setSelectedConstraint(null)
    setSelectedRoute(null)
    setSelectedPairs([])
    // the whole graph, as on the Replay Console: a shorter look-back can miss events and show the wrong verdict
    getHops(selectedCaseId)
      .then((hops) => runReplay(selectedCaseId, fullGraphLimits(hops)))
      .then((data) => {
        if (!cancelled) setSaved({ caseId: selectedCaseId, data })
      })
      .catch((err) => {
        if (!cancelled) setError(err)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [selectedCaseId, reloadTick]) // eslint-disable-line react-hooks/exhaustive-deps

  // Refresh: drop the remembered result and selections, forget cached responses and load the selected case
  // afresh from the backend (this page has no Run button; it always shows the selected case).
  const handleRefresh = () => {
    clearApiCache()
    setSaved(null)
    setSelectedNode(null)
    setSelectedConstraint(null)
    setSelectedRoute(null)
    setSelectedPairs([])
    setError(null)
    casesApi.refetch()
    setReloadTick((t) => t + 1)
  }

  // Only one highlight is active at a time -- picking a constraint clears
  // any selected route and vice versa (see the two onSelect handlers
  // passed to the cards below), so this is a simple either/or.
  const highlightSpec = selectedConstraint
    ? { type: 'constraint', before: selectedConstraint.before, after: selectedConstraint.after }
    : selectedRoute
    ? { type: 'route', eventIds: selectedRoute.eventIds }
    : selectedPairs.length
    ? { type: 'pairs', pairs: selectedPairs.map((p) => [p.a, p.b]) }
    : null

  // Verdict colouring comes from the real stage 3-4 output; null for real VBFA results.
  const nodeStatus = useMemo(() => buildNodeStatus(result), [result])

  const laid = useMemo(
    () => layoutGraph(result?.replay_graph, highlightSpec, nodeStatus),
    [result, nodeStatus, selectedConstraint, selectedRoute, selectedPairs]
  )
  // the graph builds itself node by node each time a case is loaded
  const graph = useGraphBuild({ nodes: laid.nodes, edges: laid.edges, runKey: result ? `|${laid.nodes.length}` : null })
  const { nodes, edges } = graph

  // Exactly one highlight at a time: choosing anything clears the others.
  const clearSelections = () => {
    setSelectedConstraint(null)
    setSelectedRoute(null)
    setSelectedPairs([])
  }
  const activeCase = cases.find((c) => c.case_id === selectedCaseId)
  const [panel, setPanel] = useState('inspector') // right-hand tab
  const [showConstraints, setShowConstraints] = useState(false)

  const eventLookup = useMemo(() => {
    const lookup = {}
    result?.replay_graph?.nodes?.forEach((n) => {
      lookup[n.id] = n.activity
    })
    return lookup
  }, [result])

  const paymentRoutes = useMemo(() => computePaymentRoutes(result?.replay_graph), [result])

  if (casesApi.loading) return <LoadingState label="Loading cases…" />
  if (casesApi.error) return <ErrorState error={casesApi.error} onRetry={casesApi.refetch} />

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_350px]">
        <Card className="!p-0 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e2e6ea] px-5 py-4">
            <div className="flex items-center gap-3">
              <select
                value={selectedCaseId || ''}
                onChange={(e) => setSelectedCaseId(e.target.value)}
                aria-label="Case"
                className="rs-input font-semibold"
              >
                {cases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_id}
                  </option>
                ))}
              </select>
              {result && isApplicable(result) && (
                <StatusBadge status={badgeStatus(result.stage_5_verdict.classification)} />
              )}
              {result && !isApplicable(result) && (
                <span
                  className="rounded-full bg-status-idleBg px-2.5 py-1 text-[11px] font-bold text-status-idle"
                  title={result.stage_5_verdict?.message}
                >
                  stages 1–2b only
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <div className="text-[12.5px] text-[#667585]">
                {result?.policy_version}
                {activeCase?.timestamp && `${result?.policy_version ? ' · ' : ''}${formatDateTime(activeCase.timestamp)}`}
              </div>
              <RefreshButton onClick={handleRefresh} busy={loading} />
            </div>
          </div>

          <div ref={graph.wrapRef} className={`rs-stage relative !rounded-none ${graph.building ? 'is-building' : ''}`} style={{ height: 'clamp(380px, calc(100vh - 290px), 720px)' }}>
            {loading ? (
              <LoadingState label="Running replay…" />
            ) : error ? (
              <ErrorState error={error} />
            ) : result ? (
              <ReactFlow
                key={`${selectedCaseId}-${nodes.length}`}
                nodes={nodes}
                edges={edges}
                nodeTypes={NODE_TYPES}
                onNodeClick={(_e, n) => setSelectedNode(n.data.node)}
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
            ) : null}
            {result && graph.building && <div aria-hidden="true" className="rs-scan pointer-events-none absolute inset-0 z-[5]" />}
          </div>

          <div className="flex flex-wrap items-center gap-4 border-t border-[#e2e6ea] px-5 py-3">
            {(nodeStatus ? VERDICT_LEGEND : PLAIN_LEGEND).map((l) => (
              <div key={l.label} className="flex items-center gap-1.5 text-[12px] text-[#5c6b7a]">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: l.color }} />
                {l.label}
              </div>
            ))}
          </div>
        </Card>

        {/* Right panel: tabs instead of a long stack of cards, so nothing needs scrolling to find */}
        <div className="lg:sticky lg:top-[calc(var(--nav-h)+4px)] lg:self-start">
          <TabBar
            tabs={[
              { key: 'inspector', label: 'Inspector' },
              ...(result && isApplicable(result) ? [{ key: 'pairs', label: 'Pairs' }] : []),
              { key: 'rules', label: 'Rules', badge: result?.stage_2b_constraint_extraction?.given_constraints?.length },
              ...(result && !isApplicable(result) ? [{ key: 'routes', label: 'Payment routes' }] : []),
            ]}
            active={panel}
            onChange={setPanel}
          />
          <div className="mt-3 flex flex-col gap-4 lg:max-h-[calc(100vh-var(--nav-h)-9rem)] lg:overflow-y-auto lg:pr-1">
            {panel === 'inspector' && (
              <Card>
                <div className="mb-2 text-[13px] font-bold text-[#101828]">Node Inspector</div>
                {!selectedNode ? (
                  <p className="flex items-center gap-2.5 rounded-xl border border-dashed border-[#d5dbe1] px-3 py-3 text-[12.5px] leading-snug text-[#5c6b7a]">
                    <MousePointerClick size={16} className="shrink-0 text-teal-500" />
                    Click any node to inspect its role and diagnostics.
                  </p>
                ) : (
                  <div key={selectedNode.id} className="rs-fade flex flex-col gap-1.5 text-[12.5px]">
                    <Row label="Event ID" value={selectedNode.id} />
                    <Row label="Activity" value={selectedNode.activity} />
                    <Row label="Hop" value={selectedNode.is_target ? 'target' : selectedNode.hop} />
                    <Row label="Timestamp" value={formatDateTime(selectedNode.timestamp)} />
                    {selectedNode.verdictKind ? (
                      <div className="mt-2 flex flex-col gap-1.5 border-t border-[#eef1f4] pt-2">
                        <Row label="Role" value={NODE_KIND_STYLE[selectedNode.verdictKind]?.label} />
                        {selectedNode.partners?.length > 0 && (
                          <Row label="Order-sensitive with" value={selectedNode.partners.join(', ')} />
                        )}
                      </div>
                    ) : (
                      <p className="mt-2 border-t border-[#eef1f4] pt-2 text-[11.5px] text-[#667585]">
                        No verdict for this event: this log stops at stage 2b (no pricing fields to replay).
                      </p>
                    )}
                  </div>
                )}
              </Card>

            )}
            {panel === 'pairs' && (
              <>
          {result && isApplicable(result) && (
            <OrderSensitivityCard
              result={result}
              nodeStatus={nodeStatus}
              eventLookup={eventLookup}
              selectedPairs={selectedPairs}
              onToggle={(p) => {
                setSelectedConstraint(null)
                setSelectedRoute(null)
                setSelectedPairs((cur) => togglePair(cur, p))
              }}
              onClear={() => setSelectedPairs([])}
              onRun={(chosen) => navigate(scenarioPath(selectedCaseId, unionEvents(chosen)))}
            />
          )}

              </>
            )}
            {panel === 'rules' && (
              <>
          {result && (
            <ConstraintExplanationList
              constraints={result.stage_2b_constraint_extraction.given_constraints}
              eventLookup={eventLookup}
              selected={selectedConstraint}
              onSelect={(c) => {
                clearSelections()
                setSelectedConstraint(c)
              }}
            />
          )}

              </>
            )}
            {panel === 'routes' && (
              <>
          {result && !isApplicable(result) && (
            <PaymentRoutesCard
              routes={paymentRoutes}
              eventLookup={eventLookup}
              selectedRouteKey={selectedRoute?.key}
              onSelectRoute={(key, route) => {
                clearSelections()
                setSelectedRoute(key ? { key, eventIds: route.eventIds } : null)
              }}
            />
          )}
              </>
            )}
          </div>
        </div>
      </div>

      {result && (
        <div>
          <button
            type="button"
            onClick={() => setShowConstraints((x) => !x)}
            aria-expanded={showConstraints}
            className="flex w-full items-center gap-2.5 rounded-2xl border border-[#e3e7ec] bg-white px-4 py-3 text-left shadow-card hover:border-[#cbd3da] hover:bg-[#eef2f5] active:!scale-[0.995]"
          >
            <ChevronRight size={15} className={`text-[#5c6b7a] transition-transform duration-300 ease-out ${showConstraints ? 'rotate-90' : ''}`} />
            <span className="text-[13px] font-bold text-[#101828]">Order constraints and permutable pairs</span>
            <span className="ml-auto flex flex-wrap justify-end gap-1.5 text-[11.5px] font-semibold">
              <span className="rounded-full bg-[#eef1f4] px-2 py-0.5 text-[#5c6b7a]">{result.stage_2b_constraint_extraction?.num_constraints ?? 0} locked</span>
              <span className="rounded-full bg-teal-500/10 px-2 py-0.5 text-teal-700">{result.stage_2b_constraint_extraction?.num_permutable_pairs ?? 0} permutable</span>
            </span>
          </button>
          <div className={`rs-collapse ${showConstraints ? 'is-open' : ''}`}>
            <div inert={showConstraints ? undefined : ''}>
              <div className="pt-3">
                <ConstraintSummaryCard constraintData={result.stage_2b_constraint_extraction} eventLookup={eventLookup} />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function Row({ label, value }) {
  return (
    <div className="flex items-center justify-between border-b border-[#eef1f4] py-1 last:border-0">
      <span className="text-[#667585]">{label}</span>
      <span className="font-semibold text-[#101828]">{value}</span>
    </div>
  )
}
