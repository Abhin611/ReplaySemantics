import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AlertTriangle, BarChart3, CheckCircle2, FlaskConical, Pencil, Trophy, Wrench, X } from 'lucide-react'
import { useApi } from '../lib/useApi'
import { clearApiCache, getCases, getHops, getSituations } from '../lib/api'
import { useSelectedCase } from '../lib/SelectedCaseContext'
import Card from '../components/Card'
import ChangeExplanation from '../components/ChangeExplanation'
import RefreshButton from '../components/RefreshButton'
import StatusBadge from '../components/StatusBadge'
import { LoadingState, ErrorState, EmptyState } from '../components/StatusStates'
import { editPath, formatPrecise, formatSigned, formatSignedFine } from '../lib/scenario'
import { fieldLabel, isOverBilled, lossShares, pairBadge, partialNotice, rankSituations } from '../lib/ledger'
import { fullGraphLimits } from '../lib/flow'

const SYNTHETIC = 'benchmark (synthetic)'

// Rank by loss: 1 is the lowest loss, so the best situation
function RankChip({ rank, over }) {
  if (!rank) return null
  if (over) {
    return (
      <span data-testid="rank" title="The invoice is above the compliant total: the customer is billed too much."
        className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-status-orderedBg px-2 py-0.5 text-[11px] font-bold text-status-ordered">
        <AlertTriangle size={11} />#{rank} over-billed
      </span>
    )
  }
  const best = rank === 1
  return (
    <span data-testid="rank" title={best ? 'Lowest loss: the best situation' : `Rank ${rank} by loss (1 is the lowest loss)`}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-bold ${best ? 'bg-status-passBg text-status-pass' : 'bg-[#eef1f4] text-[#5c6b7a]'}`}>
      {best && <Trophy size={11} />}#{rank}{best ? ' lowest loss' : ''}
    </span>
  )
}

// When a situation was run, in the reader's own time zone: "27 Dec, 21:19"
const runTime = (iso) => new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

function Section({ n, title, children }) {
  return (
    <Card className="rs-fade">
      <div className="mb-4 flex items-start gap-3">
        <span className="rs-pop flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[12px] font-bold text-white shadow-[0_6px_12px_-6px_rgba(13,27,41,0.7)]">{n}</span>
        <h3 className="pt-[3px] text-[15px] font-bold leading-snug text-[#101828]">{title}</h3>
      </div>
      {children}
    </Card>
  )
}

function Kv({ label, value, tone }) {
  return (
    <div className="rs-tile">
      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#667585]">{label}</div>
      <div className={`mt-1 text-[17px] font-extrabold tracking-[-0.02em] ${tone || 'text-[#101828]'}`}>{value}</div>
    </div>
  )
}

// The loss, split by where it comes from. The two parts grow in from the left when the step appears.
function LossSplit({ shares }) {
  return (
    <div className="mt-4">
      <div className="flex h-3 gap-0.5 overflow-hidden rounded-full bg-[#eef1f4]" role="img" aria-label={`loss split: ${shares.stale}% stale posted amounts, ${shares.inputs}% inputs`}>
        <div className="rs-grow-x rounded-l-full bg-amber-500" style={{ width: `${shares.stale}%` }} />
        <div className="rs-grow-x rounded-r-full bg-teal-500" style={{ width: `${shares.inputs}%`, animationDelay: '0.15s' }} />
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[11.5px] text-[#5c6b7a]">
        <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-amber-500" /> stale posted amounts · {shares.stale}%</span>
        <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-teal-500" /> price / quantity / FX / adjustment inputs · {shares.inputs}%</span>
      </div>
    </div>
  )
}

function NodeCard({ node, facts }) {
  const isPosted = node.role === 'posted'
  const border = node.role === 'context' ? 'border-[#e2e6ea] bg-[#edf1f5]' : node.deviates || node.posted?.stale ? 'border-amber-300 bg-amber-50/40' : 'border-[#e2e6ea] bg-white'
  return (
    <div className={`rounded-2xl border p-3.5 text-[12.5px] ${border}`} data-node={node.node_id}>
      <div className="flex items-center justify-between gap-2">
        <div className="font-bold text-[#101828]">{node.node_id.includes('·') ? `${node.node_id.split('·')[0]} · value you typed` : `${node.node_id} · ${node.activity}`}</div>
        {node.hop != null && <span className="rounded-full bg-[#eef1f4] px-2 py-0.5 text-[10.5px] font-semibold text-[#5c6b7a]">hop {node.hop}</span>}
      </div>
      <div className="mt-0.5 text-[11px] uppercase tracking-wide text-[#667585]">
        {node.role === 'exempt' ? 'approved exception' : node.role === 'context' ? 'context (no financial effect)' : node.role === 'posted' ? 'posted amount' : 'input'}
      </div>
      {Object.entries(node.inputs || {}).map(([k, v]) => (
        <div key={k} className="mt-1.5 flex justify-between gap-2">
          <span className="text-[#5c6b7a]">{k} (recorded)</span>
          <span className="font-semibold text-[#101828]">
            {formatPrecise(node.was?.[k])}
            {String(node.was?.[k]) !== String(v) && <span className="ml-1.5 font-normal text-[#667585]">authorised {formatPrecise(v)}</span>}
          </span>
        </div>
      ))}
      {isPosted && node.posted && (
        <div className="mt-2.5 flex flex-col gap-0.5 rounded-xl bg-white/80 px-2.5 py-2 ring-1 ring-[#e2e6ea]">
          <div className="flex justify-between"><span className="text-[#5c6b7a]">posted {node.posted.field}</span><span className="font-semibold">{formatPrecise(node.posted.value)}</span></div>
          <div className="flex justify-between"><span className="text-[#5c6b7a]">compliant value</span><span className="font-semibold">{formatPrecise(node.posted.should_be)}</span></div>
          <div className={`flex justify-between ${node.posted.stale ? 'text-amber-700' : 'text-status-pass'}`}>
            <span>gap</span><span className="font-semibold">{node.posted.stale ? formatSignedFine(node.posted.gap) : 'none (not stale)'}</span>
          </div>
        </div>
      )}
      {facts && (
        <div className="mt-2.5 rounded-xl bg-[#edf1f5] px-2.5 py-2 text-[11.5px] text-[#5c6b7a] ring-1 ring-[#eef1f4]">
          <div className="text-[10px] font-semibold uppercase tracking-wide text-[#667585]">recorded in the log</div>
          <div>{facts.timestamp}</div>
          {facts.objects?.length > 0 && <div className="truncate" title={facts.objects.map((o) => `${o.type} ${o.id}`).join(', ')}>{facts.objects.map((o) => `${o.type} ${o.id}`).join(', ')}</div>}
          {Object.entries(facts.attributes || {}).map(([k, v]) => <div key={k}>{k}: <b>{String(v)}</b></div>)}
        </div>
      )}
    </div>
  )
}


// Steps 2-6 for one situation: the same analysis whatever the situation is.
function SituationSteps({ a, start }) {
  if (!a.replayable) return <Card><div className="text-[13px] text-[#5c6b7a]">{a.description.text.join(' ')}</div></Card>
  const shares = lossShares(a.totals)
  return (
    <>
      <Section n={start} title="Nodes: inputs and the amounts that were posted">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {a.reference_node && (
            <div className="rounded-2xl border border-dashed border-[#1f3a5f]/70 bg-[#eaf0f8]/60 p-3.5 text-[12.5px]" data-node="REF">
              <div className="font-bold text-[#1f3a5f]">REF · {a.reference_node.title}</div>
              <div className="mt-0.5 text-[11px] uppercase tracking-wide text-[#667585]">start node · fixed values</div>
              {a.reference_node.lines.map((l) => (
                <div key={l.label} className="mt-1 flex justify-between gap-2"><span className="text-[#5c6b7a]">{l.label}</span><span className="font-semibold text-[#101828]">{l.text}</span></div>
              ))}
            </div>
          )}
          {a.nodes.map((n) => <NodeCard key={n.node_id} node={n} facts={n.role === 'context' || n.role === 'input' || n.role === 'exempt' ? a.event_facts?.[n.node_id] : null} />)}
        </div>
      </Section>

      <Section n={start + 1} title="Totals and the loss">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Kv label="posted total" value={formatPrecise(a.totals.posted_total)} />
          <Kv label="compliant total" value={formatPrecise(a.totals.compliant_total)} />
          <Kv label="realised loss" value={formatPrecise(a.totals.realised_loss)} tone="text-status-blocked" />
          <Kv label="total with inputs fixed only" value={formatPrecise(a.totals.corrected_inputs_total)} />
        </div>
        <LossSplit shares={shares} />
      </Section>

      <Section n={start + 2} title="Policy summary">
        <div className="flex flex-wrap items-center gap-2.5" data-testid="policy-summary">
          {Object.entries(a.policy_summary.counts).map(([k, v]) => (
            <span key={k} className={`flex items-center gap-2 rounded-full border border-[#e3e7ec] bg-[#eef2f5] py-1 pl-1 pr-3 text-[13px] ${v ? '' : 'opacity-55'}`}>
              <StatusBadge status={k.replace('_', '-')} /> <b className="text-[14px] text-[#101828]">{v}</b>
            </span>
          ))}
        </div>
        <p className="mt-3 text-[12.5px] text-[#5c6b7a]">{a.policy_summary.text} · policy <span className="font-mono font-semibold text-[#101828]">{a.policy_version}</span></p>
      </Section>

      <Section n={start + 3} title="Swappable pairs">
        {a.pairs.length === 0 ? (
          <div className="text-[13px] text-[#5c6b7a]">No pair can be swapped{a.locked_pairs.length ? ` (${a.locked_pairs.map((p) => p.join('/')).join(', ')} are fixed by the log)` : ''}.</div>
        ) : (
          <div className="flex flex-col gap-2">
            {a.pairs.map((p) => {
              const b = pairBadge(p)
              const differs = Number(p.difference) !== 0
              return (
                <div key={p.pair.join()} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-2xl border border-[#e2e6ea] px-4 py-2.5 text-[13px]">
                  <div><b className="font-mono">{p.pair.join(' / ')}</b> <span className={differs ? 'font-semibold text-status-ordered' : 'text-[#5c6b7a]'}>· {differs ? `orders differ by ${formatPrecise(p.difference)}` : 'swapping changes no value'}</span></div>
                  <div className={`text-[12px] font-semibold ${b.tone === 'blocked' ? 'text-status-blocked' : 'text-status-ordered'}`}>{b.text}</div>
                </div>
              )
            })}
          </div>
        )}
      </Section>

      <Section n={start + 4} title={`Description: ${a.description.headline}`}>
        <div className="max-w-[110ch] space-y-2 text-[13px] leading-relaxed text-[#101828]" data-testid="description">
          {a.description.text.map((t, i) => <p key={i}>{t}</p>)}
        </div>
      </Section>
    </>
  )
}

const METRICS = [
  { key: 'posted_total', label: 'Posted total', good: 'up' },
  { key: 'realised_loss', label: 'Realised loss', good: 'down' },
  { key: 'loss_from_stale_amounts', label: 'Loss from stale amounts', good: 'down' },
  { key: 'loss_from_inputs', label: 'Loss from wrong inputs', good: 'down' },
  { key: 'compliant_total', label: 'Compliant total', good: null },
]

// "Analyse the situations": the chosen situations side by side, each measured against situation 1.
function CompareSituations({ situations, ranks, onClose }) {
  const usable = situations.filter((s) => s.analysis?.replayable)
  const [picked, setPicked] = useState(() => usable.map((s) => s.n))
  const cols = usable.filter((s) => picked.includes(s.n))
  const first = situations[0].analysis?.totals
  const best = cols.length ? cols.reduce((b, s) => {
    const d = Number(s.analysis.totals.realised_loss) - Number(b.analysis.totals.realised_loss)
    return d < 0 || (d === 0 && isOverBilled(b) && !isOverBilled(s)) ? s : b
  }) : null
  const toggle = (n) => setPicked((p) => (p.includes(n) ? p.filter((x) => x !== n) : [...p, n]))
  return (
    <Card className="border-2 border-teal-500/40" data-testid="compare-situations">
      <div className="flex flex-wrap items-center gap-2">
        <BarChart3 size={17} className="text-teal-600" />
        <h2 className="mr-auto text-[16px] font-bold text-[#101828]">Analysing the situations</h2>
        <button type="button" onClick={() => setPicked(usable.map((s) => s.n))} className="rs-btn rs-btn-quiet rs-btn-sm">All</button>
        <button type="button" onClick={onClose} className="rs-btn rs-btn-quiet rs-btn-sm"><X size={13} /> Close</button>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {usable.map((s) => (
          <label key={s.n} className={`flex cursor-pointer items-center gap-2 rounded-xl border-2 px-3 py-1.5 text-[12.5px] font-semibold ${picked.includes(s.n) ? 'border-teal-500 bg-teal-50 text-teal-800' : 'border-[#e2e6ea] text-[#5c6b7a]'}`}>
            <input type="checkbox" checked={picked.includes(s.n)} onChange={() => toggle(s.n)} className="accent-teal-600" /> Situation {s.n}
          </label>
        ))}
      </div>
      {cols.length < 2 ? (
        <p className="mt-4 text-[13px] text-[#5c6b7a]">Pick at least two situations to compare.</p>
      ) : (
        <>
          {best && (
            <div className="mt-4 flex items-start gap-2 rounded-xl bg-status-passBg px-4 py-2.5 text-[13px] text-status-pass">
              <CheckCircle2 size={16} className="mt-0.5 shrink-0" />
              <span><b>Situation {best.n}</b> has the lowest loss of the ones picked: <b className="font-mono">{formatPrecise(best.analysis.totals.realised_loss)}</b>
                {best.n !== 1 && first ? <> ({formatSigned(Number(best.analysis.totals.realised_loss) - Number(first.realised_loss))} against the original)</> : ''}.{isOverBilled(best) && ' It gets there by billing the customer above the compliant total.'}</span>
            </div>
          )}
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-[#e2e6ea] align-bottom">
                  <th className="py-2 pr-4 text-[11px] uppercase tracking-wide text-[#667585]">Measure</th>
                  {cols.map((s) => (
                    <th key={s.n} className="py-2 pr-4 text-right">
                      <RankChip rank={ranks[s.n]} over={isOverBilled(s)} />
                      <div className="mt-1 text-[13px] font-bold text-[#101828]">Situation {s.n}</div>
                      <div className="ml-auto max-w-[220px] truncate text-[11px] font-normal text-[#667585]" title={s.what_changed.join('; ')}>{s.n === 1 ? 'original' : s.what_changed.join('; ')}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {METRICS.map((m) => (
                  <tr key={m.key} className="border-b border-[#eef1f4]">
                    <td className="py-2.5 pr-4 font-semibold text-[#344054]">{m.label}</td>
                    {cols.map((s) => {
                      const v = s.analysis.totals[m.key]
                      const d = first ? Number(v) - Number(first[m.key]) : 0
                      const good = !d || !m.good ? null : (d > 0) === (m.good === 'up')
                      return (
                        <td key={s.n} className="py-2.5 pr-4 text-right font-mono">
                          <div className="font-bold text-[#101828]">{formatPrecise(v)}</div>
                          {s.n !== 1 && <div className={`text-[11.5px] ${good === null ? 'text-[#667585]' : good ? 'text-status-pass' : 'text-status-blocked'}`}>{d ? formatSigned(d) : 'same'}</div>}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                <tr className="border-b border-[#eef1f4]">
                  <td className="py-2.5 pr-4 font-semibold text-[#344054]">Values changed</td>
                  {cols.map((s) => <td key={s.n} className="py-2.5 pr-4 text-right font-mono font-bold">{s.changed_values.length}</td>)}
                </tr>
                <tr>
                  <td className="py-2.5 pr-4 font-semibold text-[#344054]">Swappable pairs</td>
                  {cols.map((s) => <td key={s.n} className="py-2.5 pr-4 text-right font-mono font-bold">{s.analysis.pairs.length}</td>)}
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11.5px] text-[#667585]">#1 is the lowest loss among all situations of this case; equal losses share a number. Small figures are the change against situation 1 (the case as recorded). Green is better, red is worse.</p>
        </>
      )}
    </Card>
  )
}

// Analysis: every change you made to a case, as numbered situations. Situation 1 is the case as recorded; each swap
// or edit you ran on it (from your history) is one more situation, analysed the same way. "Analyse the situations"
// sets any of them side by side.
export default function Ledger() {
  const { selectedCaseId, setSelectedCaseId } = useSelectedCase()
  const casesApi = useApi(useCallback(() => getCases(), []))
  const cases = (casesApi.data?.cases || []).filter((c) => c.source === SYNTHETIC)
  const [tick, setTick] = useState(0)
  const [current, setCurrent] = useState(1)
  const [comparing, setComparing] = useState(false)
  // /ledger?case=…&action=…  opens the situation that recorded action made (from Best coalition, Edit Scenario and History)
  const [params] = useSearchParams()
  const urlCase = params.get('case')
  const urlAction = Number(params.get('action')) || null
  useEffect(() => {
    if (urlCase && urlCase !== selectedCaseId) setSelectedCaseId(urlCase)
  }, [urlCase]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (cases.length && !cases.some((c) => c.case_id === selectedCaseId)) setSelectedCaseId(cases[0].case_id)
  }, [cases.length, selectedCaseId]) // eslint-disable-line react-hooks/exhaustive-deps

  const hopsApi = useApi(useCallback(() => (selectedCaseId ? getHops(selectedCaseId) : Promise.resolve(null)), [selectedCaseId]), [selectedCaseId])
  const limits = hopsApi.data && hopsApi.data.case_id === selectedCaseId ? fullGraphLimits(hopsApi.data) : null
  const limKey = limits ? `${limits.maxHops}/${limits.minEvents}/${limits.maxEvents}` : ''
  const sitApi = useApi(
    useCallback(() => (selectedCaseId && limits ? getSituations(selectedCaseId, limits) : Promise.resolve(null)), [selectedCaseId, limKey]), // eslint-disable-line react-hooks/exhaustive-deps
    [selectedCaseId, limKey, tick]
  )
  const situations = sitApi.data?.case_id === selectedCaseId ? sitApi.data.situations : []
  useEffect(() => { setCurrent(1); setComparing(false) }, [selectedCaseId])
  const wanted = urlCase === selectedCaseId ? situations.find((s) => s.action_id === urlAction)?.n : null
  useEffect(() => { if (wanted) setCurrent(wanted) }, [wanted])
  const ranks = rankSituations(situations)
  const sit = situations.find((s) => s.n === current) || situations[0]
  const notice = partialNotice(situations[0]?.analysis?.limits)
  const refresh = () => { clearApiCache(); setTick((t) => t + 1) }

  if (casesApi.loading) return <LoadingState label="Loading cases…" />
  if (casesApi.error) return <ErrorState error={casesApi.error} onRetry={casesApi.refetch} />
  if (!cases.length) return <EmptyState label="Analysis needs contract terms and financial fields, which this log does not have. Open the benchmark sample log from your profile to use it." />

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-[12px] font-semibold text-[#5c6b7a]">Case
            <select value={selectedCaseId || ''} onChange={(e) => setSelectedCaseId(e.target.value)} className="rs-input mt-1 block max-w-full font-mono font-bold">
              {cases.map((c) => <option key={c.case_id} value={c.case_id}>{c.case_id}{c.blocked ? ' · BLOCKED' : ''}</option>)}
            </select>
          </label>
          <button type="button" onClick={() => setComparing((c) => !c)} disabled={situations.length < 2} data-testid="analyse-situations"
            title={situations.length < 2 ? 'Run a swap or an edit on this case first: each one becomes a situation' : 'Compare any or all situations'}
            className="rs-btn rs-btn-primary disabled:opacity-50">
            <BarChart3 size={16} /> Analyse the situations
          </button>
          {selectedCaseId && (
            <Link to={editPath(selectedCaseId, { limits })} className="rs-btn rs-btn-quiet"><Pencil size={14} /> Make a new change</Link>
          )}
          <RefreshButton onClick={refresh} className="ml-auto !py-[9px]" />
        </div>
      </Card>

      {(hopsApi.loading || sitApi.loading) && !situations.length && <LoadingState label="Rebuilding every situation of this case…" />}
      {sitApi.error && <ErrorState error={sitApi.error} onRetry={refresh} />}

      {situations.length > 0 && (
        <>
          {comparing && <CompareSituations situations={situations} ranks={ranks} onClose={() => setComparing(false)} />}

          {/* the situations, as tabs */}
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="Situations">
            {situations.map((s) => {
              const on = s.n === sit.n
              const loss = s.analysis?.totals?.realised_loss
              return (
                <button key={s.n} type="button" role="tab" aria-selected={on} onClick={() => setCurrent(s.n)} data-testid={`situation-${s.n}`}
                  className={`min-w-[150px] rounded-2xl border-2 px-3.5 py-2 text-left transition-colors ${on ? 'border-navy-900 bg-navy-900 text-white' : 'border-[#e2e6ea] bg-white text-[#101828] hover:border-[#cbd3da]'}`}>
                  <div className="mb-1 flex items-center justify-between gap-3">
                    <RankChip rank={ranks[s.n]} over={isOverBilled(s)} />
                    {s.created_at && <time dateTime={s.created_at} title={new Date(s.created_at).toLocaleString()} className={`ml-auto whitespace-nowrap text-[10.5px] ${on ? 'text-white/75' : 'text-[#667585]'}`}>{runTime(s.created_at)}</time>}
                  </div>
                  <div className="flex items-center gap-1.5 text-[13px] font-bold">
                    {s.n === 1 ? null : s.kind === 'swap' ? <FlaskConical size={13} /> : s.kind === 'fix' ? <Wrench size={13} /> : <Pencil size={13} />} Situation {s.n}
                  </div>
                  <div className={`max-w-[200px] truncate text-[11.5px] ${on ? 'text-white/75' : 'text-[#667585]'}`}>{s.n === 1 ? 'original, as recorded' : s.what_changed.join('; ')}</div>
                  {loss != null && <div className={`mt-0.5 font-mono text-[11.5px] ${on ? 'text-white/90' : 'text-[#344054]'}`}>loss {formatPrecise(loss)}</div>}
                </button>
              )
            })}
          </div>
          {situations.length === 1 && (
            <p className="text-[12.5px] text-[#5c6b7a]">Only the original so far. Each swap you open on Swap Scenario, each change you run on Edit Scenario and each best fix you open from Attribution becomes the next situation here.</p>
          )}

          {notice && (
            <div className="rs-notice !justify-start !text-[12.5px]" data-testid="partial-banner">
              <AlertTriangle size={15} className="shrink-0" /> <span><b>Partial result.</b> {notice.reasons.join('; ')}.</span>
            </div>
          )}

          <Section n={1} title={sit.n === 1 ? 'Situation 1: the case as recorded' : `Situation ${sit.n}: what you changed`}>
            <ul className="space-y-1 text-[13.5px] text-[#101828]">
              {sit.what_changed.map((w, i) => <li key={i} className="flex gap-2"><span className="text-teal-600">•</span>{w}</li>)}
            </ul>
            {sit.created_at && <div className="mt-1 text-[11.5px] text-[#667585]">run #{sit.seq} · {new Date(sit.created_at).toLocaleString()}</div>}
            {sit.explanation && <div className="mt-4 max-w-[110ch]"><ChangeExplanation explanation={sit.explanation} /></div>}
            {sit.changed_values.length > 0 && (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead><tr className="border-b border-[#e2e6ea] text-[11px] uppercase tracking-wide text-[#667585]"><th className="py-1.5 pr-3">Node</th><th className="py-1.5 pr-3">Value</th><th className="py-1.5 pr-3 text-right">Recorded</th><th className="py-1.5 pr-3 text-right">Now</th><th className="py-1.5 text-right">Change</th></tr></thead>
                  <tbody>
                    {sit.changed_values.map((c) => (
                      <tr key={`${c.node}.${c.field}`} className="border-b border-[#eef1f4]">
                        <td className="py-1.5 pr-3 font-mono font-bold">{c.node}</td>
                        <td className="py-1.5 pr-3 text-[#5c6b7a]">{fieldLabel(c.field)}</td>
                        <td className="py-1.5 pr-3 text-right font-mono text-[#667585]">{formatPrecise(c.before)}</td>
                        <td className="py-1.5 pr-3 text-right font-mono font-bold">{formatPrecise(c.after)}</td>
                        <td className="py-1.5 text-right font-mono text-[#5c6b7a]">{Number.isFinite(Number(c.after) - Number(c.before)) ? formatSigned(Number(c.after) - Number(c.before)) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {sit.error && <div className="mt-2 text-[12.5px] text-status-blocked">This change can no longer be rebuilt: {sit.error}</div>}
          </Section>

          {sit.analysis && <SituationSteps a={sit.analysis} start={2} />}
        </>
      )}
    </div>
  )
}
