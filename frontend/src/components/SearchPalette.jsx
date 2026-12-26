import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Folder, Search, X } from 'lucide-react'
import { getCases } from '../lib/api'
import { useSession } from '../lib/session'
import { useSelectedCase } from '../lib/SelectedCaseContext'

// Search over the cases of the open event log and the pages of the app. Ctrl+K or "/" opens it;
// arrow keys move, Enter opens, Esc closes.
export default function SearchPalette({ onClose, pages }) {
  const navigate = useNavigate()
  const { activeLog } = useSession()
  const { setSelectedCaseId } = useSelectedCase()
  const [q, setQ] = useState('')
  const [cases, setCases] = useState([])
  const [loading, setLoading] = useState(!!activeLog)
  const [cursor, setCursor] = useState(0)
  const inputRef = useRef(null)

  useEffect(() => {
    inputRef.current?.focus()
    if (!activeLog) return
    getCases()
      .then((d) => setCases(d?.cases || []))
      .catch(() => setCases([]))
      .finally(() => setLoading(false))
  }, [activeLog])

  const results = useMemo(() => {
    const t = q.trim().toLowerCase()
    const pageHits = pages
      .filter((p) => !t || p.label.toLowerCase().includes(t) || (p.hint || '').toLowerCase().includes(t))
      .map((p) => ({ kind: 'page', key: `p:${p.to}`, label: p.label, sub: p.hint || 'Page', icon: p.icon, go: () => navigate(p.to) }))
    const caseHits = cases
      .filter((c) => !t || c.case_id.toLowerCase().includes(t) || String(c.classification || c.verdict || '').toLowerCase().includes(t))
      .slice(0, t ? 30 : 8)
      .map((c) => ({
        kind: 'case', key: `c:${c.case_id}`, label: c.case_id,
        sub: [c.classification || c.verdict, c.hops != null ? `${c.hops} hop(s)` : null, c.source].filter(Boolean).join(' · '),
        icon: Folder,
        go: () => { setSelectedCaseId(c.case_id); navigate('/replay-console') },
      }))
    return t ? [...caseHits, ...pageHits] : [...pageHits, ...caseHits]
  }, [q, cases, pages, navigate, setSelectedCaseId])

  useEffect(() => setCursor(0), [q])
  const open = (r) => { r.go(); onClose() }
  const onKey = (e) => {
    if (e.key === 'Escape') onClose()
    else if (e.key === 'ArrowDown') { e.preventDefault(); setCursor((c) => Math.min(c + 1, results.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setCursor((c) => Math.max(c - 1, 0)) }
    else if (e.key === 'Enter' && results[cursor]) open(results[cursor])
  }

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-start justify-center bg-black/40 px-4 pt-[12vh] backdrop-blur-sm" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-label="Search" className="rs-menu-in w-full max-w-xl overflow-hidden rounded-2xl border border-[#e2e6ea] bg-white text-[#101828] shadow-float">
        <div className="flex items-center gap-2 border-b border-[#e2e6ea] px-4 py-3">
          <Search size={17} className="text-[#667585]" />
          <input ref={inputRef} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey}
            placeholder="Search a case id (e.g. 00005) or a page…" className="flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#667585]" />
          <button type="button" onClick={onClose} aria-label="Close search" className="rounded-lg p-1 text-[#667585] hover:bg-[#eef1f4]"><X size={16} /></button>
        </div>
        <div className="max-h-[55vh] overflow-y-auto p-1.5">
          {loading && <div className="px-3 py-2 text-[12.5px] text-[#667585]">Loading cases…</div>}
          {!loading && results.length === 0 && <div className="px-3 py-6 text-center text-[13px] text-[#667585]">Nothing matches “{q}”.</div>}
          {results.map((r, i) => {
            const Icon = r.icon
            return (
              <button key={r.key} type="button" onMouseEnter={() => setCursor(i)} onClick={() => open(r)}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-[13px] ${i === cursor ? 'bg-[#eef1f4]' : ''}`}>
                <Icon size={15} className="shrink-0 text-teal-600" />
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{r.label}</span>
                  {r.sub && <span className="block truncate text-[11.5px] text-[#667585]">{r.sub}</span>}
                </span>
                <span className="text-[10.5px] uppercase tracking-wide text-[#667585]">{r.kind === 'case' ? 'open case' : 'page'}</span>
                {i === cursor && <ArrowRight size={13} className="text-[#667585]" />}
              </button>
            )
          })}
        </div>
        <div className="border-t border-[#e2e6ea] px-4 py-2 text-[11px] text-[#667585]">↑ ↓ to move · Enter to open · Esc to close · Ctrl+K opens search anywhere</div>
      </div>
    </div>
  , document.body)
}
