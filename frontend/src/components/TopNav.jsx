import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  ChevronDown, Clock, Database, Layers, LayoutGrid, LogOut, Pencil, UserRound, FlaskConical, Folder, GitBranch, History, LayoutDashboard, Menu, PieChart,
  PlayCircle, Search, Share2, ShieldCheck, SlidersHorizontal, X,
} from 'lucide-react'
import { useSession } from '../lib/session'
import ThemeMenu from './ThemeMenu'
import SearchPalette from './SearchPalette'
import NotificationsMenu from './NotificationsMenu'

const MAIN = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/cases', label: 'Cases', icon: Folder },
  { to: '/replay-console', label: 'Replay Console', icon: PlayCircle },
]
// The pages that look at one case in different ways sit in one "Views" menu, so the bar stays short.
const VIEWS = [
  { to: '/ledger', label: 'Analysis', icon: Layers, hint: 'Every change you made to a case, side by side' },
  { to: '/replay-graph', label: 'Replay Graph', icon: Share2, hint: 'The event graph behind a case' },
  { to: '/scenario', label: 'Swap Scenario', icon: FlaskConical, hint: 'Run events in a different order' },
  { to: '/edit', label: 'Edit Scenario', icon: Pencil, hint: 'Change any value and see what it moves' },
  { to: '/attribution', label: 'Attribution', icon: PieChart, hint: 'Who caused how much of the loss' },
]
const AFTER = [{ to: '/history', label: 'History', icon: Clock }]
const SYSTEM = [
  { to: '/policies', label: 'Policies', icon: ShieldCheck },
  { to: '/audit-log', label: 'Audit Log', icon: History },
  { to: '/settings', label: 'Settings', icon: SlidersHorizontal },
]
const isActivePath = (pathname, link) => (link.end ? pathname === link.to : pathname.startsWith(link.to))

// The signed-in user: who they are, the log they are working on, their profile, and signing out.
function UserMenu({ compact }) {
  const { profile, activeLog, signOut } = useSession()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!e.target.closest?.('[data-user-menu]')) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])
  const initials = (profile?.name || profile?.email || '?').split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
  const go = (to) => { setOpen(false); navigate(to) }
  const item = 'flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-[13px] text-[#a9b8c5] transition-colors hover:bg-white/5 hover:text-white'
  return (
    <div className="relative ml-1" data-user-menu>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} data-testid="user-menu" title={profile?.name}
        className="flex items-center gap-2.5 rounded-xl py-1 pl-1 pr-2 text-left transition-colors hover:bg-white/10">
        {profile?.photo_url
          ? <img src={profile.photo_url} alt="" referrerPolicy="no-referrer" className="h-8 w-8 rounded-full" />
          : <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-teal-400 to-teal-500 text-[11px] font-bold text-white">{initials}</span>}
        <span className={`hidden min-w-0 max-w-[140px] ${compact ? '' : 'min-[1100px]:block'}`}>
          <span className="block truncate text-[12px] font-semibold leading-tight">{profile?.name}</span>
          <span className="block truncate text-[10.5px] leading-tight text-[#7f93a3]">{profile?.email}</span>
        </span>
      </button>
      {open && (
        <div role="menu" className="rs-menu-surface rs-menu-in absolute right-0 top-[calc(100%+14px)] w-60 origin-top-right overflow-hidden rounded-2xl p-1.5" style={{ transformOrigin: 'top right' }}>
          {activeLog && <div className="truncate border-b border-white/10 px-3 py-2 text-[11.5px] text-[#a9b8c5]" title={activeLog.label}>Working on: <span className="text-white">{activeLog.label}</span></div>}
          <button role="menuitem" className={item} onClick={() => go('/profile')}><UserRound size={15} /> Your profile</button>
          <button role="menuitem" className={item} onClick={() => go('/load-log')}><Database size={15} /> Load another log</button>
          <button role="menuitem" className={item} onClick={() => { setOpen(false); signOut().then(() => navigate('/')) }} data-testid="sign-out"><LogOut size={15} /> Sign out</button>
        </div>
      )}
    </div>
  )
}

// A dropdown in the bar (Views, System): a button that lights up when one of its pages is open.
function NavMenu({ id, label, icon: Icon, links, active, open, setOpen, btnRef, hideLabel }) {
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!e.target.closest?.(`[data-menu="${id}"]`)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open, id, setOpen])
  return (
    <div className="relative" data-menu={id}>
      <button
        ref={btnRef}
        type="button"
        onClick={() => setOpen(!open)}
        aria-haspopup="menu"
        aria-expanded={open}
        title={label}
        className={`relative z-10 flex items-center gap-1.5 whitespace-nowrap rounded-xl px-2.5 py-2 text-[13px] transition-colors duration-200 ${
          active ? 'font-semibold text-white' : 'text-[#a9b8c5] hover:bg-white/[0.06] hover:text-white'
        }`}
      >
        <Icon size={15} className={active ? 'text-teal-300' : ''} />
        <span className={hideLabel && !active ? 'hidden' : ''}>{active ? links.find((l) => l.isActive)?.label || label : label}</span>
        <ChevronDown size={13} className={`transition-transform duration-300 ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div role="menu" className="rs-menu-surface rs-menu-in absolute left-0 top-[calc(100%+14px)] w-64 overflow-hidden rounded-2xl p-1.5">
          {links.map((l) => {
            const LIcon = l.icon
            return (
              <NavLink
                key={l.to}
                to={l.to}
                role="menuitem"
                className={({ isActive }) =>
                  `flex items-start gap-2.5 rounded-xl px-3 py-2 text-[13px] transition-colors ${
                    isActive ? 'bg-white/10 font-semibold text-white' : 'text-[#9fb0bf] hover:bg-white/5 hover:text-white'
                  }`
                }
              >
                <LIcon size={15} className="mt-0.5 shrink-0" />
                <span>
                  <span className="block">{l.label}</span>
                  {l.hint && <span className="block text-[11px] font-normal text-[#7f93a3]">{l.hint}</span>}
                </span>
              </NavLink>
            )
          })}
        </div>
      )}
    </div>
  )
}

// Top navigation bar. A single pill slides under whichever page or menu is open. The case views sit in one
// "Views" menu and the system pages in "System", so the bar stays short. Below 768px it folds into a menu.
// When the links do not fit, the bar gives things up in stages (1: the user's name, 2: the brand name,
// 3: the labels of the links that are not open).
export default function TopNav() {
  const { pathname } = useLocation()
  const navRef = useRef(null)
  const trackRef = useRef(null)
  const [fit, setFit] = useState({ stage: 0, run: 0 })
  const refit = () => setFit((f) => ({ stage: 0, run: f.run + 1 }))
  const itemRefs = useRef({})
  const [pill, setPill] = useState(null)
  const [openMenu, setOpenMenu] = useState(null) // 'views' | 'system' | null
  const [mobileOpen, setMobileOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const viewsActive = VIEWS.some((l) => isActivePath(pathname, l))
  const systemActive = SYSTEM.some((l) => isActivePath(pathname, l))
  const flat = [...MAIN, ...AFTER]

  const measure = () => {
    const track = trackRef.current
    const active = flat.find((l) => isActivePath(pathname, l))
    const key = active ? active.to : viewsActive ? 'views' : systemActive ? 'system' : null
    const el = key && itemRefs.current[key]
    if (!track || !el) return setPill(null)
    const left = el.offsetLeft + (el.offsetParent !== track && el.offsetParent ? el.offsetParent.offsetLeft : 0)
    const width = el.offsetWidth
    setPill((p) => (p && p.left === left && p.width === width ? p : { left, width }))
  }
  useLayoutEffect(refit, [pathname])
  useLayoutEffect(() => {
    const nav = navRef.current
    const track = trackRef.current
    if (nav && track && track.offsetWidth > nav.clientWidth && fit.stage < 3) setFit((f) => ({ ...f, stage: f.stage + 1 }))
    else measure()
  }, [fit.stage, fit.run]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    window.addEventListener('resize', refit)
    document.fonts?.ready?.then(refit)
    return () => window.removeEventListener('resize', refit)
  }, [])
  useEffect(() => {
    setOpenMenu(null)
    setMobileOpen(false)
  }, [pathname])
  // Ctrl+K (or Cmd+K, or "/") opens search from anywhere
  useEffect(() => {
    const onKey = (e) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable
      if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
        e.preventDefault()
        setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const link = (l) => {
    const Icon = l.icon
    const active = isActivePath(pathname, l)
    return (
      <NavLink
        key={l.to}
        to={l.to}
        end={l.end}
        ref={(el) => { itemRefs.current[l.to] = el }}
        title={l.label}
        className={`group/link relative z-10 flex items-center gap-2 whitespace-nowrap rounded-xl px-2.5 py-2 text-[13px] transition-colors duration-200 ${
          active ? 'font-semibold text-white' : 'text-[#a9b8c5] hover:bg-white/[0.06] hover:text-white'
        }`}
      >
        <Icon size={15} strokeWidth={2} className={`transition-transform duration-300 ease-spring group-hover/link:scale-110 ${active ? 'text-teal-300' : ''}`} />
        <span className={active || fit.stage < 3 ? '' : 'hidden'}>{l.label}</span>
      </NavLink>
    )
  }
  const withActive = (links) => links.map((l) => ({ ...l, isActive: isActivePath(pathname, l) }))
  const iconBtn = 'relative flex h-9 w-9 items-center justify-center rounded-xl text-[#a9b8c5] transition-colors hover:bg-white/10 hover:text-white'

  return (
    <header className="rs-glass-dark rs-nav-in absolute inset-x-3 top-3 z-40 rounded-[20px] text-white lg:inset-x-5">
      <span aria-hidden="true" className="rs-nav-beam" />
      <div className="flex h-[52px] items-center gap-3.5 px-3 lg:px-4">
        <NavLink to="/dashboard" className="group flex shrink-0 items-center gap-2.5" aria-label="ReplaySemantics home">
          <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-gradient-to-br from-teal-400 to-teal-500 shadow-[inset_0_1px_0_rgba(255,255,255,0.35),0_4px_10px_-4px_rgba(42,157,143,0.8)] transition-transform duration-500 ease-spring group-hover:rotate-[-8deg] group-hover:scale-105">
            <GitBranch size={17} strokeWidth={2.5} />
          </span>
          <span className={`hidden text-[15px] font-bold tracking-tight ${fit.stage >= 2 ? '' : 'min-[1100px]:inline'}`}>ReplaySemantics</span>
        </NavLink>

        <span className="hidden h-6 w-px bg-white/10 md:block" aria-hidden="true" />

        <nav ref={navRef} aria-label="Main" className="relative hidden min-w-0 flex-1 md:block">
          <div ref={trackRef} className="relative flex w-fit items-center gap-0.5">
            <span
              aria-hidden="true"
              className="absolute inset-y-0 rounded-xl bg-white/[0.12] shadow-[inset_0_1px_0_rgba(255,255,255,0.14)] ring-1 ring-inset ring-white/10 transition-[left,width,opacity] duration-500 ease-spring"
              style={pill ? { left: pill.left, width: pill.width, opacity: 1 } : { left: 0, width: 0, opacity: 0 }}
            >
              <span className="absolute inset-x-4 bottom-[3px] h-[2px] rounded-full bg-teal-400" />
            </span>
            {MAIN.map(link)}
            <NavMenu id="views" label="Views" icon={LayoutGrid} links={withActive(VIEWS)} active={viewsActive}
              open={openMenu === 'views'} setOpen={(o) => setOpenMenu(o ? 'views' : null)}
              btnRef={(el) => { itemRefs.current.views = el }} hideLabel={fit.stage >= 3} />
            {AFTER.map(link)}
            <NavMenu id="system" label="System" icon={SlidersHorizontal} links={withActive(SYSTEM)} active={systemActive}
              open={openMenu === 'system'} setOpen={(o) => setOpenMenu(o ? 'system' : null)}
              btnRef={(el) => { itemRefs.current.system = el }} hideLabel={fit.stage >= 3} />
          </div>
        </nav>
        <div className="flex-1 md:hidden" />

        <div className="flex shrink-0 items-center gap-1">
          <button type="button" aria-label="Search (Ctrl+K)" title="Search cases and pages (Ctrl+K)" onClick={() => setSearchOpen(true)} className={iconBtn}>
            <Search size={16} />
          </button>
          <ThemeMenu buttonClass={iconBtn} />
          <NotificationsMenu buttonClass={iconBtn} />
          <UserMenu compact={fit.stage >= 1} />
          <button
            type="button"
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMobileOpen((o) => !o)}
            className="flex h-9 w-9 items-center justify-center rounded-xl text-[#a9b8c5] hover:bg-white/10 hover:text-white md:hidden"
          >
            {mobileOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <nav aria-label="Mobile" className="rs-menu-in grid max-h-[70vh] gap-0.5 overflow-y-auto border-t border-white/10 p-2 md:hidden">
          {[...MAIN, ...VIEWS, ...AFTER, ...SYSTEM].map((l) => {
            const Icon = l.icon
            return (
              <NavLink
                key={l.to}
                to={l.to}
                end={l.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13.5px] ${
                    isActive ? 'bg-white/10 font-semibold text-white' : 'text-[#9fb0bf] hover:bg-white/5'
                  }`
                }
              >
                <Icon size={16} /> {l.label}
              </NavLink>
            )
          })}
        </nav>
      )}
      {searchOpen && <SearchPalette onClose={() => setSearchOpen(false)} pages={[...MAIN, ...VIEWS, ...AFTER, ...SYSTEM]} />}
    </header>
  )
}
