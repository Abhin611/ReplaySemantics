import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, FlaskConical, ShieldCheck, X } from 'lucide-react'
import Card from './Card'
import { useApi } from '../lib/useApi'
import { getWhatIfAttribution } from '../lib/attributionApi'
import { formatAttributionAmount, formatSignedAttribution, friendlyApiError } from '../lib/attributionHelpers'
import { LoadingState } from './StatusStates'

// Attribution under an order the user picked on Swap Scenario, side by side with the official attribution.
// Only the policy order (or any order of a PASS case) gives the official numbers; every other order is a what-if.
export default function WhatIfAttribution({ caseId, order, limits, official, backTo, onClose }) {
  const api = useApi(
    useCallback(() => getWhatIfAttribution(caseId, order, limits), [caseId, order.join(','), JSON.stringify(limits)]), // eslint-disable-line react-hooks/exhaustive-deps
    [caseId, order.join(','), JSON.stringify(limits)]
  )
  const d = api.data
  const officialValues = official?.attribution?.values || null
  const officialWithheld = official && !official.verdict?.attribution_allowed
  const players = d?.attribution?.players || []
  const acts = Object.fromEntries((d?.player_metadata || []).map((p) => [p.event_id, p.activity]))
  const tone = d?.is_official ? 'border-status-pass/40' : 'border-indigo-400/50'

  return (
    <Card className={`border-2 ${tone}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${d?.is_official ? 'bg-status-passBg text-status-pass' : 'bg-indigo-50 text-indigo-700'}`}>
            {d?.is_official ? <ShieldCheck size={18} /> : <FlaskConical size={18} />}
          </span>
          <div>
            <h2 className="text-[16px] font-bold text-[#101828]">
              Attribution for the order <span className="font-mono">{order.join(' → ')}</span>
            </h2>
            {d && (
              <p className={`mt-0.5 text-[13px] font-semibold ${d.is_official ? 'text-status-pass' : 'text-indigo-700'}`}>
                {d.is_official ? 'This is the policy order, so this is the official result.' : 'What-if only. The policy does not use this order, so this is not the official result.'}
              </p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {backTo && (
            <Link to={backTo} className="rs-btn rs-btn-quiet rs-btn-sm"><ArrowLeft size={13} /> Back to Swap Scenario</Link>
          )}
          <button type="button" onClick={onClose} className="rs-btn rs-btn-quiet rs-btn-sm"><X size={13} /> Show official only</button>
        </div>
      </div>

      {api.loading && <LoadingState label="Replaying every group of events in this order…" />}
      {api.error && <div className="mt-3 rounded-lg bg-status-blockedBg px-3 py-2 text-[12.5px] text-status-blocked">{friendlyApiError(api.error)}</div>}

      {d && (
        <>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-[#e2e6ea] text-[11px] uppercase tracking-wide text-[#667585]">
                  <th className="py-2 pr-3">Event</th>
                  <th className="py-2 pr-3 text-right">Official share</th>
                  <th className="py-2 pr-3 text-right">Share in this order</th>
                  <th className="py-2 text-right">Difference</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p) => {
                  const w = d.attribution.values?.[p]
                  const o = officialValues?.[p]
                  const diff = o != null && w != null ? Number(w) - Number(o) : null
                  return (
                    <tr key={p} className="border-b border-[#eef1f4]">
                      <td className="py-2.5 pr-3"><b className="font-mono">{p}</b> <span className="text-[#5c6b7a]">{acts[p]}</span></td>
                      <td className="py-2.5 pr-3 text-right font-mono">{officialWithheld ? <span className="text-status-blocked">withheld</span> : formatAttributionAmount(o)}</td>
                      <td className="py-2.5 pr-3 text-right font-mono font-bold">{formatAttributionAmount(w)}</td>
                      <td className={`py-2.5 text-right font-mono ${diff ? (diff > 0 ? 'text-status-pass' : 'text-status-blocked') : 'text-[#667585]'}`}>
                        {diff == null ? '—' : diff === 0 ? 'same' : formatSignedAttribution(diff.toFixed(6))}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[12.5px] leading-relaxed text-[#5c6b7a]">
            Every group of events was replayed in the order <span className="font-mono">{d.full_order.join(' → ')}</span>
            {d.official_order ? <> (the policy order is <span className="font-mono">{d.official_order.join(' → ')}</span>)</> : ' (the policy cannot order this case)'}.
            The shares in this order add up to {formatAttributionAmount(players.reduce((s, p) => s + Number(d.attribution.values?.[p] || 0), 0).toFixed(6))}.
          </p>
        </>
      )}
    </Card>
  )
}
