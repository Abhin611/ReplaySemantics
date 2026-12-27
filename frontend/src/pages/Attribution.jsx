import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../lib/useApi'
import { clearApiCache, getAnalysis, getCases, getHops, recordAction } from '../lib/api'
import { limitsBody } from '../lib/history'
import { analysisPath } from '../lib/scenario'
import {
  getAttribution,
  getBestCoalition,
  getCoalitions,
  getCoalitionsCsv,
  getEvidence,
  getEvidencePacket,
} from '../lib/attributionApi'
import { fullGraphLimits } from '../lib/flow'
import {
  blockedPairsSummary,
  buildAttributionRows,
  buildDownloadFilename,
  formatAttributionAmount,
  formatSignedAttribution,
  friendlyApiError,
  isAttributionWithheld,
  isNonBenchmarkError,
  parseBudgetInput,
  verdictDisplayLabel,
} from '../lib/attributionHelpers'
import { useSelectedCase } from '../lib/SelectedCaseContext'
import BestCoalitionCard from '../components/BestCoalitionCard'
import Card from '../components/Card'
import CoalitionTable from '../components/CoalitionTable'
import EvidenceViewer from '../components/EvidenceViewer'
import WhatIfAttribution from '../components/WhatIfAttribution'
import RefreshButton from '../components/RefreshButton'
import StatusBadge from '../components/StatusBadge'
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates'

const POS_COLOR = '#2a9d8f'
const NEG_COLOR = '#d9534f'
const ZERO_COLOR = '#94a3b8'

function ShareTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const r = payload[0].payload
  return (
    <div className="rounded-xl border border-[#e3e7ec] bg-white px-3 py-2 text-[12px] shadow-float">
      <div className="font-bold text-[#101828]">
        {r.event_id} <span className="font-normal text-[#5c6b7a]">{r.activity}</span>
      </div>
      <div className="mt-1 font-mono text-[#101828]">
        φ = {formatSignedAttribution(r.display_value)}
      </div>
      {r.exact_ratio && !r.decimal_is_exact && (
        <div className="font-mono text-[10.5px] text-[#667585]">exact: {r.exact_ratio}</div>
      )}
      <div className="mt-0.5 text-[11px] text-[#5c6b7a]">
        {r.exempt ? 'Approved exception (zero share)' : r.sign === 'negative' ? 'Negative contribution' : r.sign === 'zero' ? 'Zero contribution' : 'Positive contribution'}
      </div>
    </div>
  )
}

export default function Attribution() {
  const { selectedCaseId, setSelectedCaseId } = useSelectedCase()
  const [refreshTick, setRefreshTick] = useState(0)
  const [csvBusy, setCsvBusy] = useState(false)
  const [actionError, setActionError] = useState(null)
  const [budget, setBudget] = useState('3')
  const [appliedBudget, setAppliedBudget] = useState('3')
  const [budgetError, setBudgetError] = useState(null)
  // Best coalition by number of corrections, or by money: each correction costs what the user types
  const [budgetMode, setBudgetMode] = useState('count') // 'count' | 'money'
  const [costs, setCosts] = useState({})
  const [appliedCosts, setAppliedCosts] = useState(null)
  // Arriving from Swap Scenario: ?case=…&order=e3,e2&max_hops=…  shows the attribution of that order next to the official one
  const [params, setParams] = useSearchParams()
  const urlOrder = (params.get('order') || '').split(',').filter(Boolean)
  const urlLimits = params.get('max_hops')
    ? { maxHops: Number(params.get('max_hops')), minEvents: Number(params.get('min_events') ?? 3), maxEvents: params.get('max_events') ? Number(params.get('max_events')) : null }
    : null
  const backTo = (params.get('back') || '').startsWith('/scenario') ? params.get('back') : null
  useEffect(() => {
    const c = params.get('case')
    if (c && c !== selectedCaseId) setSelectedCaseId(c)
  }, [params]) // eslint-disable-line react-hooks/exhaustive-deps

  const casesApi = useApi(useCallback(() => getCases(), []), [refreshTick])
  const cases = casesApi.data?.cases || []

  useEffect(() => {
    if (!selectedCaseId && cases.length) setSelectedCaseId(cases[0].case_id)
  }, [cases, selectedCaseId, setSelectedCaseId])

  const hopsApi = useApi(
    useCallback(() => (selectedCaseId ? getHops(selectedCaseId) : Promise.resolve(null)), [selectedCaseId]),
    [selectedCaseId, refreshTick]
  )
  const urlLimKey = urlLimits ? `${urlLimits.maxHops}/${urlLimits.minEvents}/${urlLimits.maxEvents}` : ''
  const limits = useMemo(
    () => (urlLimits && params.get('case') === selectedCaseId ? urlLimits : hopsApi.data ? fullGraphLimits(hopsApi.data) : null),
    [hopsApi.data, urlLimKey, selectedCaseId] // eslint-disable-line react-hooks/exhaustive-deps
  )
  const limKey = limits ? `${limits.maxHops}/${limits.minEvents}/${limits.maxEvents}` : ''

  const attrApi = useApi(
    useCallback(
      () => (selectedCaseId && limits ? getAttribution(selectedCaseId, limits) : Promise.resolve(null)),
      [selectedCaseId, limKey] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [selectedCaseId, limKey, refreshTick]
  )
  const coalApi = useApi(
    useCallback(
      () => (selectedCaseId && limits ? getCoalitions(selectedCaseId, limits) : Promise.resolve(null)),
      [selectedCaseId, limKey] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [selectedCaseId, limKey, refreshTick]
  )
  const evApi = useApi(
    useCallback(
      () => (selectedCaseId && limits ? getEvidence(selectedCaseId, limits) : Promise.resolve(null)),
      [selectedCaseId, limKey] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [selectedCaseId, limKey, refreshTick]
  )
  const bestApi = useApi(
    useCallback(
      () => (selectedCaseId && limits && !(budgetMode === 'money' && !appliedCosts) ? getBestCoalition(selectedCaseId, appliedBudget, limits, budgetMode === 'money' ? appliedCosts : null) : Promise.resolve(null)),
      [selectedCaseId, limKey, appliedBudget, budgetMode, JSON.stringify(appliedCosts)] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [selectedCaseId, limKey, appliedBudget, budgetMode, JSON.stringify(appliedCosts), refreshTick]
  )

  // each node's recorded, policy and posted values, shown beside the cost boxes
  const valuesApi = useApi(
    useCallback(
      () => (selectedCaseId && limits && budgetMode === 'money' ? getAnalysis(selectedCaseId, limits) : Promise.resolve(null)),
      [selectedCaseId, limKey, budgetMode] // eslint-disable-line react-hooks/exhaustive-deps
    ),
    [selectedCaseId, limKey, budgetMode, refreshTick]
  )
  // costs belong to one case, and a result never outlives the numbers it was worked out from
  useEffect(() => {
    setCosts({})
    setAppliedCosts(null)
    setBudgetError(null)
  }, [selectedCaseId])

  // Keep the recommended fix as a situation of this case, then open its full report on the Analysis page
  const navigate = useNavigate()
  const [reportBusy, setReportBusy] = useState(false)
  const openReport = async () => {
    setReportBusy(true)
    setActionError(null)
    const saved = await recordAction({
      kind: 'fix', case_id: selectedCaseId, subset: bestApi.data.best.members, limits: limitsBody(limits),
      budget: String(appliedBudget), costs: budgetMode === 'money' ? appliedCosts : {},
    })
    setReportBusy(false)
    if (saved?.action) navigate(analysisPath(selectedCaseId, saved.action.id))
    else setActionError('The full report could not be opened. Please try again.')
  }

  const handleRefresh = () => {
    clearApiCache()
    setActionError(null)
    setRefreshTick((t) => t + 1)
  }

  const handleDownloadCsv = async (downloadFn) => {
    if (!selectedCaseId || !limits) return
    setCsvBusy(true)
    setActionError(null)
    try {
      const csv = await getCoalitionsCsv(selectedCaseId, limits)
      downloadFn(csv, buildDownloadFilename('coalitions', selectedCaseId, 'csv'))
    } catch (err) {
      setActionError(friendlyApiError(err))
    } finally {
      setCsvBusy(false)
    }
  }

  const handleDownloadPacket = async (downloadJsonFn) => {
    if (!selectedCaseId || !limits) return
    setActionError(null)
    try {
      const budgetArg = withheld ? null : appliedBudget
      const pkt = await getEvidencePacket(selectedCaseId, budgetArg, limits)
      downloadJsonFn(pkt, buildDownloadFilename('evidence-packet', selectedCaseId, 'json'))
    } catch (err) {
      setActionError(friendlyApiError(err))
    }
  }

  const handleApplyBudget = () => {
    const parsed = parseBudgetInput(budget)
    if (!parsed.ok) {
      setBudgetError(parsed.error)
      return
    }
    if (budgetMode === 'money') {
      const players = (attrData?.player_metadata || []).map((p) => p.event_id)
      const bad = players.find((p) => !parseBudgetInput(costs[p] ?? '').ok)
      if (bad) {
        setAppliedCosts(null)
        setBudgetError(`Enter a cost (a plain number, 0 or more) for ${bad}.`)
        return
      }
      setAppliedCosts(Object.fromEntries(players.map((p) => [p, String(costs[p]).trim()])))
    }
    setBudgetError(null)
    setAppliedBudget(parsed.value)
  }
  const switchBudgetMode = (mode) => {
    setBudgetMode(mode)
    setBudgetError(null)
    if (mode === 'count') {
      setBudget('3')
      setAppliedBudget('3')
      setAppliedCosts(null)
    } else {
      setBudget('')
      setAppliedCosts(null)
    }
  }
  const closeWhatIf = () => {
    const next = new URLSearchParams(params)
    next.delete('order')
    next.delete('back')
    setParams(next, { replace: true })
  }

  const attrData = attrApi.data
  const { rows } = useMemo(() => buildAttributionRows(attrData), [attrData])
  const withheld = isAttributionWithheld(attrData)
  const blockedInfo = useMemo(() => blockedPairsSummary(attrData?.blocked_details), [attrData])

  if (casesApi.loading && !cases.length) return <LoadingState label="Loading cases…" />
  if (casesApi.error && !cases.length) {
    return <ErrorState error={{ message: friendlyApiError(casesApi.error) }} onRetry={handleRefresh} />
  }
  if (!cases.length) return <EmptyState label="No cases found in the active event log." />

  const isLoadingCase = hopsApi.loading || (limits && (attrApi.loading || coalApi.loading || evApi.loading))
  const notApplicable = isNonBenchmarkError(attrApi.error)
  const caseError = !notApplicable ? (hopsApi.error || attrApi.error) : null
  const isPolicyOrdered = attrData?.verdict?.classification === 'POLICY_ORDERED'

  return (
    <div className="rs-stagger flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card>
          <label htmlFor="attribution-case" className="text-[12px] font-medium text-[#5c6b7a]">Case</label>
          <select
            id="attribution-case"
            value={selectedCaseId || ''}
            onChange={(e) => {
              setActionError(null)
              setSelectedCaseId(e.target.value)
            }}
            className="rs-input mt-1.5 w-full !text-[14px] font-bold"
          >
            {cases.map((c) => (
              <option key={c.case_id} value={c.case_id}>
                {c.case_id}
              </option>
            ))}
          </select>
        </Card>
        <Card>
          <div className="text-[12px] font-medium text-[#5c6b7a]">Verdict & Eligibility</div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {attrData ? (
              <>
                <StatusBadge status={verdictDisplayLabel(attrData.verdict?.classification)} />
                <span className={`text-[11.5px] font-semibold ${attrData.verdict?.attribution_allowed ? 'text-status-pass' : 'text-status-blocked'}`}>
                  {attrData.verdict?.attribution_allowed ? 'Attribution eligible' : 'Withheld'}
                </span>
              </>
            ) : notApplicable ? (
              <span className="rounded-full bg-[#eef1f4] px-2.5 py-1 text-[11px] font-bold text-[#5c6b7a]">NOT APPLICABLE</span>
            ) : (
              <span className="text-[12px] text-[#667585]">—</span>
            )}
          </div>
        </Card>
        <Card>
          <div className="text-[12px] font-medium text-[#5c6b7a]">Realised Loss (synthetic)</div>
          <div className="mt-1.5 font-mono text-[22px] font-extrabold leading-tight tracking-[-0.02em] text-[#101828]">
            {attrData ? formatAttributionAmount(attrData.financial_summary?.realized_loss) : '—'}
          </div>
          <div className="mt-0.5 text-[10.5px] text-[#667585]">Not EUR · exact Decimal units</div>
        </Card>
        <Card className="flex flex-col justify-between">
          <div>
            <div className="text-[12px] font-medium text-[#5c6b7a]">Policy</div>
            <div className="mt-1.5 font-mono text-[16px] font-bold leading-tight text-[#101828]">
              {attrData?.policy_version || '—'}
            </div>
          </div>
          <div className="mt-2 flex justify-end">
            <RefreshButton onClick={handleRefresh} busy={isLoadingCase} />
          </div>
        </Card>
      </div>

      {urlOrder.length > 0 && selectedCaseId && limits && (
        <WhatIfAttribution caseId={selectedCaseId} order={urlOrder} limits={limits} official={attrData} backTo={backTo} onClose={closeWhatIf} />
      )}

      {actionError && (
        <div className="flex items-start gap-2 rounded-xl border border-status-blocked/20 bg-status-blockedBg px-4 py-3 text-[12.5px] text-status-blocked">
          <AlertTriangle size={15} className="mt-0.5 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {isLoadingCase && <LoadingState label="Computing exact Shapley attribution…" />}

      {!isLoadingCase && notApplicable && (
        <Card>
          <div className="flex items-start gap-3">
            <Info size={18} className="mt-0.5 shrink-0 text-[#5c6b7a]" />
            <div>
              <div className="text-[14px] font-bold text-[#101828]">Attribution not applicable for this log</div>
              <p className="mt-1 max-w-2xl text-[13px] leading-relaxed text-[#5c6b7a]">
                {attrApi.error?.message || 'Real event logs without pricing fields stop at Stage 2b (order constraints). Switch to the synthetic benchmark log to compute exact Shapley attribution and evidence artifacts.'}
              </p>
            </div>
          </div>
        </Card>
      )}

      {!isLoadingCase && caseError && (
        <ErrorState error={{ message: friendlyApiError(caseError) }} onRetry={handleRefresh} />
      )}

      {!isLoadingCase && attrData && withheld && (
        <Card className="border-status-blocked/30 bg-status-blockedBg/40">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 shrink-0 text-status-blocked" />
            <div>
              <div className="text-[14px] font-bold text-status-blocked">Attribution withheld — case is BLOCKED</div>
              <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-[#344054]">
                {attrData.attribution?.reason ||
                  'Legal correction orders disagree and the business policy does not settle which order is authoritative. Numeric Shapley values are refused so misleading attribution is never shown.'}
              </p>
              {blockedInfo.pairs.length > 0 && (
                <div className="mt-2 text-[12px] text-[#344054]">
                  <span className="font-semibold">Disagreeing / unresolved pairs:</span>{' '}
                  <span className="font-mono">{blockedInfo.pairs.join(', ')}</span>
                </div>
              )}
              {(attrData.attribution?.blocked_reason_codes?.length > 0 || blockedInfo.reasonCodes.length > 0) && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {[...new Set([...(attrData.attribution?.blocked_reason_codes || []), ...blockedInfo.reasonCodes])].map((code) => (
                    <span key={code} className="rounded bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-status-blocked ring-1 ring-status-blocked/20">
                      {code}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Card>
      )}

      {!isLoadingCase && attrData && !withheld && (
        <>
          {isPolicyOrdered && (
            <div className="flex items-start gap-2 rounded-xl border border-status-ordered/25 bg-status-orderedBg/60 px-4 py-2.5 text-[12px] text-status-ordered">
              <Info size={15} className="mt-0.5 shrink-0" />
              <span>
                <b>POLICY-ORDERED:</b> orders differed on interacting corrections, and policy{' '}
                <span className="font-mono font-semibold">{attrData.policy_version}</span> resolved the order
                {attrData.applied_rules?.length ? ` via rule(s) ${attrData.applied_rules.join(', ')}` : ''}.
              </span>
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[14px] font-bold text-[#101828]">Exact Shapley Values (φ per Correction Event)</h2>
                {attrData.attribution?.efficiency?.holds && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-status-passBg px-2 py-0.5 text-[10.5px] font-bold text-status-pass">
                    <CheckCircle2 size={11} /> exact efficiency verified
                  </span>
                )}
              </div>
              <p className="mb-3 max-w-[78ch] text-[11.5px] leading-snug text-[#5c6b7a]">
                Computed with exact rational (Fraction) weights over all {attrData.coalition_summary?.total_coalitions} real replay coalitions.
                Shares sum exactly to v(N) − v(∅) = <b className="font-mono">{formatAttributionAmount(attrData.attribution?.grand_coalition_value)}</b>.
              </p>
              <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] text-[#5c6b7a]">
                <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: POS_COLOR }} /> positive contribution</span>
                <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: NEG_COLOR }} /> negative contribution</span>
                <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: ZERO_COLOR }} /> zero / exempt</span>
              </div>
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer>
                  <BarChart data={rows} margin={{ top: 10, right: 12, left: -4, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#eef1f4" />
                    <XAxis dataKey="event_id" tickLine={false} axisLine={{ stroke: '#dfe4e9' }} tick={{ fontSize: 11, fontFamily: 'JetBrains Mono', fill: '#5c6b7a' }} />
                    <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 11, fontFamily: 'JetBrains Mono', fill: '#5c6b7a' }} />
                    <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="3 3" />
                    <Tooltip content={<ShareTooltip />} cursor={{ fill: 'rgba(42, 157, 143, 0.07)' }} />
                    <Bar dataKey="numeric_value" radius={[6, 6, 0, 0]} maxBarSize={64}>
                      {rows.map((r) => (
                        <Cell
                          key={r.event_id}
                          fill={r.sign === 'negative' ? NEG_COLOR : r.sign === 'zero' ? ZERO_COLOR : POS_COLOR}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="!p-0 overflow-hidden">
              <h2 className="border-b border-[#e2e6ea] px-5 py-4 text-[14px] font-bold text-[#101828]">
                Event Attribution Detail
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-[#e2e6ea] text-[10.5px] uppercase tracking-wide text-[#667585]">
                      <th className="px-5 py-3 font-semibold">Event</th>
                      <th className="px-3 py-3 text-right font-semibold">φ (6 dp display)</th>
                      <th className="px-3 py-3 font-semibold">Contribution</th>
                      <th className="px-3 py-3 font-semibold">Exact Ratio</th>
                    </tr>
                  </thead>
                  <tbody className="rs-rows" key={selectedCaseId}>
                    {rows.map((r) => (
                      <tr key={r.event_id} className="border-b border-[#eef1f4] last:border-0 hover:bg-[#edf1f5]">
                        <td className="px-5 py-3 font-semibold text-[#101828]">
                          <span className="font-mono">{r.event_id}</span>{' '}
                          <span className="font-normal text-[#5c6b7a]">{r.activity}</span>
                          {r.exempt && (
                            <span className="ml-2 rounded bg-[#eef1f4] px-1.5 py-0.5 text-[10px] font-semibold text-[#5c6b7a]">
                              exempt
                            </span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 text-right font-mono font-semibold text-[#101828]">
                          {formatSignedAttribution(r.display_value)}
                        </td>
                        <td className="px-3 py-3">
                          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-[#eef1f4]" aria-hidden="true">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${r.barWidthPct}%`,
                                background: r.sign === 'negative' ? NEG_COLOR : r.sign === 'zero' ? ZERO_COLOR : POS_COLOR,
                              }}
                            />
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 font-mono text-[11px] text-[#667585]">
                          {r.decimal_is_exact ? r.value : r.exact_ratio || r.value}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        </>
      )}

      {!isLoadingCase && attrData && (
        <BestCoalitionCard
          result={withheld || (budgetMode === 'money' && !appliedCosts) ? null : bestApi.data}
          values={valuesApi.data?.case_id === selectedCaseId ? valuesApi.data.nodes : []}
          onOpenReport={openReport}
          reportBusy={reportBusy}
          budget={budget}
          onBudgetChange={(v) => {
            setBudget(v)
            if (budgetMode === 'money') setAppliedCosts(null)
            if (budgetError) setBudgetError(null)
          }}
          onApplyBudget={handleApplyBudget}
          loading={bestApi.loading}
          error={!withheld ? bestApi.error : null}
          validationError={budgetError}
          mode={budgetMode}
          onModeChange={switchBudgetMode}
          players={attrData?.player_metadata || []}
          costs={costs}
          onCostChange={(p, v) => { setCosts((c) => ({ ...c, [p]: v })); setAppliedCosts(null); if (budgetError) setBudgetError(null) }}
          disabled={withheld}
          disabledReason={withheld ? 'Best-coalition selection is withheld because this case is BLOCKED (orders disagree without policy resolution).' : null}
        />
      )}

      {!isLoadingCase && coalApi.error && !notApplicable && (
        <div role="alert" className="rounded-xl border border-status-blocked/20 bg-status-blockedBg px-4 py-3 text-[12.5px] text-status-blocked">
          Could not load coalition table: {friendlyApiError(coalApi.error)}
        </div>
      )}

      {!isLoadingCase && coalApi.data && (
        <CoalitionTable table={coalApi.data} onDownloadCsv={handleDownloadCsv} downloading={csvBusy} />
      )}

      {!isLoadingCase && evApi.error && !notApplicable && (
        <div role="alert" className="rounded-xl border border-status-blocked/20 bg-status-blockedBg px-4 py-3 text-[12.5px] text-status-blocked">
          Could not load evidence artifact: {friendlyApiError(evApi.error)}
        </div>
      )}

      {!isLoadingCase && evApi.data && (
        <EvidenceViewer evidence={evApi.data} onDownloadPacket={handleDownloadPacket} />
      )}
    </div>
  )
}
