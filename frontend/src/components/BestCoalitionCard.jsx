import { AlertTriangle, CheckCircle2, Target } from 'lucide-react'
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
}) {
  const isWithheld = result?.status === 'withheld' || disabled
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Target size={16} className="text-teal-600" />
            <h2 className="text-[14px] font-bold text-[#101828]">Cost-Constrained Best Coalition</h2>
            {!isWithheld && result?.using_placeholder_uniform_costs && (
              <span className="inline-flex items-center gap-1 rounded-full bg-status-orderedBg px-2.5 py-0.5 text-[10.5px] font-bold text-status-ordered">
                <AlertTriangle size={11} /> using placeholder uniform costs
              </span>
            )}
          </div>
          <p className="mt-0.5 text-[11.5px] text-[#5c6b7a]">
            Selects <b>which</b> corrections to fund within a remediation budget — separate from execution order or swap scenarios.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="coalition-budget" className="text-[11.5px] font-semibold text-[#5c6b7a]">Budget</label>
          <input
            id="coalition-budget"
            type="text"
            inputMode="decimal"
            disabled={isWithheld}
            aria-invalid={validationError ? 'true' : undefined}
            aria-label="Remediation budget"
            value={budget}
            onChange={(e) => onBudgetChange?.(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !isWithheld && !loading) onApplyBudget?.()
            }}
            className="rs-input w-24 font-mono text-[12.5px] disabled:cursor-not-allowed disabled:opacity-50"
          />
          <button
            type="button"
            disabled={loading || isWithheld}
            onClick={() => onApplyBudget?.()}
            className="rounded-lg bg-navy-900 px-3 py-1.5 text-[12px] font-semibold text-white hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Solving…' : 'Optimize'}
          </button>
        </div>
      </div>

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

      {!isWithheld && result?.cost_warning && (
        <div className="mt-3 flex items-start gap-2 rounded-lg bg-status-orderedBg/70 px-3 py-2 text-[11.5px] text-status-ordered">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <span>{result.cost_warning}</span>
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
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">Selected Coalition</div>
              <div className="mt-1 flex items-center gap-1.5 font-mono text-[16px] font-bold text-[#101828]">
                <CheckCircle2 size={15} className="text-status-pass" />
                {result.best.label}
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">
                {result.best.size} event{result.best.size === 1 ? '' : 's'} · {result.counts?.feasible_coalitions} feasible
              </div>
            </div>
            <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">Financial Improvement</div>
              <div className="mt-1 font-mono text-[16px] font-bold text-[#101828]">
                {formatAttributionAmount(result.best.improvement_vs_empty)}
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">v(S) − v(∅) (synthetic units)</div>
            </div>
            <div className="rounded-xl border border-[#e8ecf0] bg-[#f8fafc] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#5c6b7a]">Cost / Budget</div>
              <div className="mt-1 font-mono text-[16px] font-bold text-[#101828]">
                {result.best.total_cost} <span className="text-[12px] font-normal text-[#667585]">/ {result.budget}</span>
              </div>
              <div className="mt-0.5 text-[11px] text-[#5c6b7a]">{result.cost_source}</div>
            </div>
          </div>
          {result.runner_up && (
            <div className="text-[11.5px] text-[#5c6b7a]">
              Runner-up: <span className="font-mono font-semibold text-[#101828]">{result.runner_up.label}</span>{' '}
              (cost <span className="font-mono">{result.runner_up.total_cost}</span>, improvement{' '}
              <span className="font-mono">{formatAttributionAmount(result.runner_up.improvement_vs_empty)}</span>)
            </div>
          )}
          <p className="text-[12px] leading-relaxed text-[#344054]">{result.explanation}</p>
        </div>
      )}
    </Card>
  )
}
