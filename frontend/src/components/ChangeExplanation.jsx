import { Star } from 'lucide-react'
import { formatSigned } from '../lib/scenario'

const KIND = { edited: 'changed', order: 'order', knock_on: 'knock-on' }

// the causes worth reading: differences below half a cent are left out
export const shownCauses = (ex) => (ex?.causes || []).filter((c) => !c.tiny)

// Why the total moved, in plain English. Every sentence and amount comes from the backend (replay_core/whychange.py).
export default function ChangeExplanation({ explanation: ex, title = 'Why the result changed' }) {
  if (!ex) return null
  return (
    <div data-testid="change-explanation" className="text-[13px] leading-relaxed text-[#344054]">
      <h3 className="mb-1.5 text-[14px] font-bold text-[#101828]">{title}</h3>
      <p className="font-semibold text-[#101828]">{ex.headline}</p>
      {ex.critical && (
        <div className="mt-2 flex items-start gap-2 rounded-lg bg-status-orderedBg px-3 py-2 text-status-ordered">
          <Star size={14} className="mt-[3px] shrink-0" /><span>{ex.critical}</span>
        </div>
      )}
      <ul className="mt-2.5 flex flex-col gap-2.5">
        {shownCauses(ex).map((c, i) => {
          const v = Number(c.effect)
          return (
            <li key={i} className={`border-l-2 pl-3 ${c.critical ? 'border-amber-400' : 'border-[#e2e6ea]'}`}>
              <div className="flex flex-wrap items-center gap-2">
                <b className="font-mono text-[#101828]">{c.node}</b>
                <span className="rounded bg-[#eef1f4] px-1.5 text-[10.5px] font-semibold text-[#5c6b7a]">{KIND[c.kind]}</span>
                <span className={`ml-auto font-mono text-[12px] font-bold ${v > 0 ? 'text-status-pass' : v < 0 ? 'text-status-blocked' : 'text-[#667585]'}`}>{formatSigned(c.effect)}</span>
              </div>
              <div>{c.text}</div>
            </li>
          )
        })}
      </ul>
      <p className="mt-3 border-t border-[#e2e6ea] pt-2.5">{ex.result}</p>
    </div>
  )
}
