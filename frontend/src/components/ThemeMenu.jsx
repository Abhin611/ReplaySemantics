import { useEffect, useState } from 'react'
import { Check, Palette } from 'lucide-react'
import { THEMES, useTheme } from '../lib/theme'

// The theme picker in the top bar: Light, Dim, Dark or Ledger (the project theme).
export default function ThemeMenu({ buttonClass }) {
  const [theme, setTheme] = useTheme()
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!e.target.closest?.('[data-theme-menu]')) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])
  const current = THEMES.find((t) => t.id === theme)
  return (
    <div className="relative" data-theme-menu>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}
        aria-label={`Theme: ${current.label}. Change theme`} title={`Theme: ${current.label}`} className={buttonClass} data-testid="theme-toggle">
        <Palette size={16} />
      </button>
      {open && (
        <div role="menu" className="rs-menu-surface rs-menu-in absolute right-0 top-[calc(100%+14px)] w-64 overflow-hidden rounded-2xl p-1.5" style={{ transformOrigin: 'top right' }}>
          <div className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-[#7f93a3]">Theme</div>
          {THEMES.map((t) => {
            const on = t.id === theme
            return (
              <button key={t.id} type="button" role="menuitemradio" aria-checked={on} onClick={() => { setTheme(t.id); setOpen(false) }}
                data-theme-option={t.id}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-[13px] ${on ? 'bg-white/10 text-white' : 'text-[#c7d3dd] hover:bg-white/5'}`}>
                {/* a small preview: page colour, text colour, accent */}
                <span className="flex h-7 w-9 shrink-0 items-center justify-center gap-0.5 rounded-lg ring-1 ring-white/20" style={{ background: t.swatch[0] }}>
                  <span className="h-3.5 w-1.5 rounded-full" style={{ background: t.swatch[1] }} />
                  <span className="h-3.5 w-1.5 rounded-full" style={{ background: t.swatch[2] }} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{t.label}</span>
                  <span className="block text-[11px] text-[#7f93a3]">{t.hint}</span>
                </span>
                {on && <Check size={14} className="text-teal-300" />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
