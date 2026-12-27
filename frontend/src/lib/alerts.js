// Which saved runs the bell counts as new.
export const ALERT_KEY = 'rs:bell-alerts'
export const ALERT_OPTIONS = [
  { key: 'all', label: 'Every run', hint: 'The bell counts every run you save.' },
  { key: 'blocked', label: 'Only BLOCKED', hint: 'The bell counts only runs whose verdict is BLOCKED.' },
  { key: 'none', label: 'Nothing', hint: 'The bell never shows a number. Your runs are still listed when you open it.' },
]
export const ALERT_KEYS = ALERT_OPTIONS.map((o) => o.key)

// The saved runs that are newer than `seen` and that the user wants to be told about.
export function newAlerts(actions, seen, choice) {
  if (choice === 'none') return []
  return actions.filter((a) => a.created_at > seen && (choice === 'all' || a.snapshot?.verdict === 'BLOCKED'))
}
