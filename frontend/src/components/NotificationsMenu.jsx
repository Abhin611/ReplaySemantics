import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Bell, CheckCheck } from 'lucide-react'
import { getHistory } from '../lib/api'
import { useSession } from '../lib/session'
import { usePref } from '../lib/prefs'
import { ALERT_KEY, ALERT_KEYS, newAlerts } from '../lib/alerts'

const SEEN_KEY = 'rs:notifications-seen'
const readSeen = () => { try { return localStorage.getItem(SEEN_KEY) || '' } catch { return '' } }

function ago(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

// The bell: your latest saved runs (swaps, edits, cases). A dot shows how many arrived since you last opened it.
export default function NotificationsMenu({ buttonClass }) {
  const { profile } = useSession()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [seen, setSeen] = useState(readSeen)
  const [alerts] = usePref(ALERT_KEY, ALERT_KEYS, 'all') // chosen on the Settings page

  const load = useCallback(() => {
    if (!profile) return
    getHistory().then((d) => setItems((d?.actions || []).slice().sort((a, b) => b.seq - a.seq).slice(0, 8))).catch(() => {})
  }, [profile])
  useEffect(load, [load, pathname])
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!e.target.closest?.('[data-notifications]')) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  const fresh = new Set(newAlerts(items, seen, alerts).map((a) => a.id))
  const unread = fresh.size
  const markSeen = () => {
    const newest = items[0]?.created_at || new Date().toISOString()
    try { localStorage.setItem(SEEN_KEY, newest) } catch { /* ignore */ }
    setSeen(newest)
  }
  const toggle = () => { if (!open) load(); setOpen(!open) }

  return (
    <div className="relative" data-notifications>
      <button type="button" aria-label={`Notifications${unread ? `, ${unread} new` : ''}`} title="Your latest runs" onClick={toggle} className={buttonClass}>
        <Bell size={16} />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-status-blocked px-1 text-[9.5px] font-bold text-white ring-2 ring-navy-950">{unread}</span>
        )}
      </button>
      {open && (
        <div role="menu" className="rs-menu-surface rs-menu-in absolute right-0 top-[calc(100%+14px)] w-80 overflow-hidden rounded-2xl p-1.5" style={{ transformOrigin: 'top right' }}>
          <div className="flex items-center justify-between px-3 py-2">
            <span className="text-[12.5px] font-semibold text-white">Latest runs</span>
            {unread > 0 && (
              <button type="button" onClick={markSeen} className="flex items-center gap-1 text-[11.5px] text-teal-300 hover:text-teal-200"><CheckCheck size={13} /> Mark all read</button>
            )}
          </div>
          {items.length === 0 && <div className="px-3 py-4 text-[12.5px] text-[#9fb0bf]">Nothing yet. Runs, swaps and edits you make show up here.</div>}
          {items.map((a) => (
            <button key={a.id} type="button" role="menuitem" onClick={() => { setOpen(false); markSeen(); navigate('/history') }}
              className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left text-[12.5px] text-[#c7d3dd] hover:bg-white/5">
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${fresh.has(a.id) ? 'bg-teal-400' : 'bg-white/20'}`} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-white">{a.snapshot?.title || a.kind}</span>
                <span className="block text-[11px] text-[#7f93a3]">#{a.seq} · {a.case_id} · {ago(a.created_at)}</span>
              </span>
            </button>
          ))}
          {items.length > 0 && (
            <button type="button" onClick={() => { setOpen(false); markSeen(); navigate('/history') }} className="mt-1 w-full rounded-xl px-3 py-2 text-center text-[12px] font-semibold text-teal-300 hover:bg-white/5">Open History</button>
          )}
        </div>
      )}
    </div>
  )
}
