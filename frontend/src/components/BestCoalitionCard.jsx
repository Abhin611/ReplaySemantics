import { AlertTriangle, CheckCircle2, Coins, Hash, Target } from 'lucide-react'
import Card from './Card'
import { formatAttributionAmount } from '../lib/attributionHelpers'

export default function BestCoalitionCard({
  result,
  budget,
  onBudgetChange,
  onApplyBudget,
  loading = false,
  error = null,
  validationError = null,
  disabled = false,
  disabledReason = null,
  mode = 'count',
  onModeChange,
  players = [],
  costs = {},
  onCostChange,
}) {
  const isWithheld = result?.status === 'withheld' || disabled
  const money = mode === 'money'
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Target size={16} className="text-teal-600" />
            <h2 className="text-[14px] font-bold text-[#101828]">Best coalition: what to fix within a budget</h2>
            {!isWithheld && !money && result?.using_placeholder_uniform_costs && (
              <span className="inline-flex items-center gap-1 rounded-full bg-status-orderedBg px-2.5 py-0.5 text-[10.5px] font-bold text-status-ordered">
                <AlertTriangle size={11} /> every correction counts as 1
              </span>
            )}
          </div>
          <p className="mt-0.5 text-[12px] text-[#5c6b7a]">
            {money
              ? 'Type what each correction costs and how much money you have. It picks the corrections that recover the most money without going over.'
              : 'Pick how many corrections you can afford. It picks the ones that recover the most money.'}
          </p>
          <div role="tablist" aria-label="Budget type" className="mt-2.5 inline-flex rounded-xl border border-[#e2e6ea] bg-[#eef1f4] p-0.5 text-[12px] font-semibold">
            <button type="button" role="tab" aria-selected={!money} disabled={isWithheld} onClick={() => onModeChange?.('count')}
              className={`flex items-center gap-1.5 rounded-[10px] px-3 py-1.5 ${!money ? 'bg-white text-[#101828] shadow-sm' : 'text-[#5c6b7a]'}`}>
              <Hash size={13} /> Number of corrections
            </button>
            <button type="button" role="tab" aria-selected={money} disabled={isWithheld} onClick={() => onModeChange?.('money')}
              className={`flex items-center gap-1.5 rounded-[10px] px-3 py-1.5 ${money ? 'bg-white text-[#101828] shadow-sm' : 'text-[#5c6b7a]'}`}>
              <Coins size={13} /> Money
            </button>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="coalition-budget" className="text-[11.5px] font-semibold text-[#5c6b7a]">{money ? 'Money available' : 'Corrections you can afford'}</label>
          <input
            id="coalition-budget"
            type="text"
            inputMode="decimal"
            disabled={isWithheld}
            aria-invalid={validationError ? 'true' : undefined}
            aria-label={money ? 'Money available' : 'Number of corrections you can afford'}
            placeholder={money ? 'e.g. 50000' : ''}
            value={budget}
            onChange={(e) => onBudgetChange?.(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !isWithheld && !loading) onApplyBudget?.()
            }}
            className={`rs-input ${money ? 'w-32' : 'w-20'} font-mono text-[12.5px] disabled:cursor-not-allowed disabled:opacity-50`}
          />
          <button
            type="button"
            disabled={loading || isWithheld}
            onClick={() => onApplyBudget?.()}
            className="rounded-lg bg-navy-900 px-3 py-1.5 text-[12px] font-semibold text-white hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Working…' : 'Find best'}
          </button>
        </div>
      </div>

      {money && !isWithheld && (
        <div className="mt-3 rounded-xl border border-[#e2e6ea] bg-[#f8fafc] p-3">
          <div className="mb-2 text-[11.5px] font-semibold text-[#344054]">Cost of each correction</div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {players.map((p) => (
              <label key={p.event_id} className="flex items-center justify-between gap-2 rounded-lg bg-white px-2.5 py-1.5 text-[12.5px] ring-1 ring-[#e2e6ea]">
                <span><b className="font-mono">{p.event_id}</b> <span className="text-[#5c6b7a]">{p.activity}</span></span>
                <input type="text" inputMode="decimal" aria-label={`Cost of correcting ${p.event_id}`} placeholder="cost"
                  value={costs[p.event_id] ?? ''} onChange={(e) => onCostChange?.(p.event_id, e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !loading) onApplyBudget?.() }}
                  className="rs-input w-28 !py-1 text-right font-mono text-[12.5px]" />
              </label>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-[#667585]">The policy does not hold real costs yet, so type your own. Same units as the money recovered.</p>
        </div>
      )}

      {validationError && !isWithheld && (
        <div role="alert" className="mt-2.5 rounded-lg bg-status-blockedBg/70 px-3 py-2 text-[11.5px] text-status-blocked">
          {validationError}
        </div>
      )}

      {error && !isWithheld && (
        <div role="alert" className="mt-2.5 rounded-lg bg-status-blockedBg/70 px-3 py-2 text-[11.5px] text-status-blocked">
          Could not compute best coalition: {error.message || String(error)}
        </div>
      )}

      {!isWithheld && !money && result?.cost_warning && (
        <div className="mt-3 flex items-start gap-2 rounded-lg bg-status-orderedBg/70 px-3 py-2 text-[11.5px] text-status-ordered">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <span>Real costs per correction are not in the policy yet, so every correction counts as 1. Switch to <b>Money</b> to type your own costs.</span>
        </div>
      )}

      {isWithheld && (
        <div className="mt-3 rounded-lg bg-status-blockedBg/60 px-3 py-2 text-[12px] text-status-blocked">
          {disabledReason || result?.explanation || 'Best-coalition optimization is withheld because this case is BLOCKED.'}
        </div>
      )}

      {!isWithheld && result && result.status === 'infeasible' && (
        <div className="mt-3 rounded-lg bg-status-orderedBg/70 px-3 py-2 text-[12px] text-status-ordered">
          {result.explanation}
        </div>
      )}

      {!isWithheld && result && result.status === 'optimal' && result.best && (
        <div className="mt-4 space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-teal-500/30 bg-teal-500/[0.06] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">Fix these</div>
              <div className="mt-1 flex items-center gap-1.5 font-mono text-[16px] font-bold text-[#101828]">
                <CheckCircle2 size={15} className="text-status-pass" />
                {result.best.label}
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">
                {result.best.size} event{result.best.size === 1 ? '' : 's'} · {result.counts?.feasible_coalitions} groups fit the budget
              </div>
            </div>
            <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">Money recovered</div>
              <div className="mt-1 font-mono text-[16px] font-bold text-[#101828]">
                {formatAttributionAmount(result.best.improvement_vs_empty)}
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">if only these are fixed</div>
            </div>
            <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">{money ? 'Cost / money available' : 'Corrections / allowed'}</div>
              <div className="mt-1 font-mono text-[16px] font-bold text-[#101828]">
                {result.best.total_cost} <span className="text-[12px] font-normal text-[#667585]">/ {result.budget}</span>
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">{result.cost_source === 'custom' ? 'your costs' : 'each correction counts as 1'}</div>
            </div>
          </div>
          {result.runner_up && (
            <div className="text-[11.5px] text-[#5c6b7a]">
              Next best: <span className="font-mono font-semibold text-[#101828]">{result.runner_up.label}</span>{' '}
              (cost <span className="font-mono">{result.runner_up.total_cost}</span>, recovers{' '}
              <span className="font-mono">{formatAttributionAmount(result.runner_up.improvement_vs_empty)}</span>)
            </div>
          )}

        </div>
      )}
    </Card>
  )
}
