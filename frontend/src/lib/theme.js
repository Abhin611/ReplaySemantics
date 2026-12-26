import { useEffect, useState } from 'react'

// The four themes. The choice is kept in this browser (localStorage 'rs:theme') and applied as classes on <html>
// (index.html applies it before the first paint):
//   light  -> (none)          dim    -> dark dim   (dim builds on the dark colours)
//   dark   -> dark            ledger -> ledger     (the project theme: ledger paper, ink and ledger-green)
export const THEMES = [
  { id: 'light', label: 'Light', hint: 'Bright and clear', swatch: ['#f5f7fa', '#0d1b29', '#2a9d8f'] },
  { id: 'dim', label: 'Dim', hint: 'Between light and dark', swatch: ['#3a4554', '#e6edf3', '#2a9d8f'] },
  { id: 'dark', label: 'Dark', hint: 'Easy on the eyes at night', swatch: ['#132131', '#e6edf3', '#2a9d8f'] },
  { id: 'ledger', label: 'Ledger', hint: 'Project theme: ledger paper and green ink', swatch: ['#fbf7ec', '#1c3a30', '#2f6b55'] },
]
const KEY = 'rs:theme'
const IDS = THEMES.map((t) => t.id)

function read() {
  try {
    const t = localStorage.getItem(KEY)
    return IDS.includes(t) ? t : 'light'
  } catch {
    return 'light'
  }
}

export function applyTheme(theme) {
  const c = document.documentElement.classList
  c.toggle('dark', theme === 'dark' || theme === 'dim')
  c.toggle('dim', theme === 'dim')
  c.toggle('ledger', theme === 'ledger')
}

export function useTheme() {
  const [theme, setTheme] = useState(read)
  useEffect(() => {
    applyTheme(theme)
    try {
      localStorage.setItem(KEY, theme)
    } catch {
      /* private window: the choice lasts until the tab closes */
    }
  }, [theme])
  return [theme, setTheme]
}
