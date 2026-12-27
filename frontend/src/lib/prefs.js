// Choices kept in this browser (localStorage). A change reaches every component that uses the same choice at once,
// so the Settings page and the top bar never disagree.
import { useCallback, useSyncExternalStore } from 'react'

const listeners = new Set()
const memory = new Map() // used when the browser blocks localStorage: the choice then lasts until the tab closes

export function readPref(key, allowed, fallback) {
  let value = memory.get(key)
  try {
    value = localStorage.getItem(key) ?? value
  } catch {
    /* private window */
  }
  return allowed.includes(value) ? value : fallback
}

export function writePref(key, value) {
  memory.set(key, value)
  try {
    localStorage.setItem(key, value)
  } catch {
    /* private window */
  }
  listeners.forEach((fn) => fn())
}

function subscribe(fn) {
  listeners.add(fn)
  window.addEventListener('storage', fn) // changed in another tab
  return () => {
    listeners.delete(fn)
    window.removeEventListener('storage', fn)
  }
}

export function usePref(key, allowed, fallback) {
  const value = useSyncExternalStore(subscribe, () => readPref(key, allowed, fallback))
  const set = useCallback((v) => writePref(key, v), [key])
  return [value, set]
}
