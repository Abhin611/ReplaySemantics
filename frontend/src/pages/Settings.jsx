import { Link } from 'react-router-dom'
import { Check } from 'lucide-react'
import Card from '../components/Card'
import SpeedControl from '../components/SpeedControl'
import { useSession } from '../lib/session'
import { useTheme, THEMES } from '../lib/theme'
import { useReplaySpeed } from '../lib/useReplaySpeed'
import { usePref } from '../lib/prefs'
import { ALERT_KEY, ALERT_KEYS, ALERT_OPTIONS } from '../lib/alerts'

function Section({ title, hint, children }) {
  return (
    <Card>
      <h2 className="text-[14px] font-bold text-[#101828]">{title}</h2>
      <p className="mt-0.5 max-w-[68ch] text-[12.5px] leading-relaxed text-[#5c6b7a]">{hint}</p>
      <div className="mt-4">{children}</div>
    </Card>
  )
}

const choice = (on) => `flex items-center gap-3 rounded-xl border px-3.5 py-3 text-left transition-colors ${
  on ? 'border-teal-500 bg-teal-500/[0.07]' : 'border-[#e2e6ea] hover:bg-[#edf1f5]'}`

// Every choice here takes effect at once and is remembered in this browser.
export default function Settings() {
  const { profile } = useSession()
  const [theme, setTheme] = useTheme()
  const { speedKey, setSpeedKey } = useReplaySpeed()
  const [alerts, setAlerts] = usePref(ALERT_KEY, ALERT_KEYS, 'all')

  return (
    <div className="rs-stagger flex w-full max-w-5xl flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="truncate text-[15px] font-bold text-[#101828]">{profile.name}</div>
            <div className="truncate text-[13px] text-[#5c6b7a]">{profile.email}</div>
          </div>
          <Link to="/profile" className="rounded-lg px-2.5 py-1 text-[12.5px] font-semibold text-teal-600 hover:bg-teal-500/10">Edit profile and logs</Link>
        </div>
      </Card>

      <Section title="Theme" hint="The same four themes as the palette button in the top bar.">
        <div role="radiogroup" aria-label="Theme" className="grid gap-2.5 sm:grid-cols-2">
          {THEMES.map((t) => (
            <button key={t.id} type="button" role="radio" aria-checked={theme === t.id} onClick={() => setTheme(t.id)} data-setting-theme={t.id} className={choice(theme === t.id)}>
              <span className="flex h-8 w-11 shrink-0 items-center justify-center gap-0.5 rounded-lg ring-1 ring-[#c2cad2]" style={{ background: t.swatch[0] }}>
                <span className="h-4 w-1.5 rounded-full" style={{ background: t.swatch[1] }} />
                <span className="h-4 w-1.5 rounded-full" style={{ background: t.swatch[2] }} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[13px] font-semibold text-[#101828]">{t.label}</span>
                <span className="block text-[12px] text-[#667585]">{t.hint}</span>
              </span>
              {theme === t.id && <Check size={15} className="text-teal-600" />}
            </button>
          ))}
        </div>
      </Section>

      <Section title="Replay speed" hint="How fast the animated replays play. Instant shows every stage at once.">
        <SpeedControl value={speedKey} onChange={setSpeedKey} />
      </Section>

      <Section title="Bell alerts" hint="Which of your saved runs the bell in the top bar counts as new.">
        <div role="radiogroup" aria-label="Bell alerts" className="grid gap-2.5 sm:grid-cols-3">
          {ALERT_OPTIONS.map((o) => (
            <button key={o.key} type="button" role="radio" aria-checked={alerts === o.key} onClick={() => setAlerts(o.key)} data-setting-alerts={o.key} className={choice(alerts === o.key)}>
              <span className="min-w-0 flex-1">
                <span className="block text-[13px] font-semibold text-[#101828]">{o.label}</span>
                <span className="block text-[12px] leading-snug text-[#667585]">{o.hint}</span>
              </span>
              {alerts === o.key && <Check size={15} className="shrink-0 text-teal-600" />}
            </button>
          ))}
        </div>
      </Section>
    </div>
  )
}
