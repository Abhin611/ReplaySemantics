// src/lib/attributionHelpers.js
//
// Pure helpers (no React, no Vite env imports) for the Attribution page.
// Can be imported directly by Node in scripts/check-lib.mjs.

export function verdictDisplayLabel(classification) {
  if (!classification) return null
  if (classification === 'POLICY_ORDERED') return 'POLICY-ORDERED'
  return String(classification)
}

export function isAttributionWithheld(payload) {
  if (!payload) return true
  const verdict = payload.verdict || {}
  const attr = payload.attribution || {}
  return !verdict.attribution_allowed || attr.status !== 'valid' || !attr.values_display
}

// Plain numeric formatting for synthetic benchmark units (NEVER EUR).
export function formatAttributionAmount(value) {
  if (value === null || value === undefined || value === '') return '—'
  const s = String(value)
  const n = Number(s)
  if (!Number.isFinite(n)) return s
  if (n !== 0 && Math.abs(n) < 0.01) {
    return n.toFixed(6).replace(/0+$/, '').replace(/\.$/, '')
  }
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  }).format(n)
}

export function formatSignedAttribution(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value)
  if (n === 0) return '0.00'
  return `${n > 0 ? '+' : '−'}${formatAttributionAmount(Math.abs(n))}`
}

// Safe percentage width [0..100] based on maxAbs across all values (handles negative and all-zero).
export function contributionBarWidth(value, maxAbs) {
  const n = Number(value)
  const m = Number(maxAbs)
  if (!Number.isFinite(n) || !Number.isFinite(m) || m <= 0 || n === 0) return 0
  return Math.min(100, Math.max(2, (Math.abs(n) / m) * 100))
}

// Build normalized rows for the Shapley chart and table.
// Handles positive, negative, and zero contributions safely without assuming rows[0] is positive.
export function buildAttributionRows(payload) {
  if (!payload || isAttributionWithheld(payload)) return { rows: [], maxAbs: 0, total: 0 }
  const attr = payload.attribution
  const metaById = Object.fromEntries((payload.player_metadata || []).map((m) => [m.event_id, m]))
  const displayValues = attr.values_display || {}
  const exactValues = attr.values || {}
  const exactRatios = attr.values_exact || {}
  const players = attr.players || Object.keys(displayValues).sort()

  const rawRows = players.map((id) => {
    const disp = displayValues[id] ?? '0'
    const num = Number(disp)
    const meta = metaById[id] || {}
    const ratioInfo = exactRatios[id] || null
    const sign = num > 0 ? 'positive' : num < 0 ? 'negative' : 'zero'
    return {
      event_id: id,
      activity: meta.activity || id,
      node_type: meta.node_type || null,
      correction_id: meta.correction_id || null,
      hop: meta.hop ?? null,
      exempt: !!meta.exempt,
      value: exactValues[id] ?? disp,
      display_value: disp,
      numeric_value: Number.isFinite(num) ? num : 0,
      exact_ratio: ratioInfo ? ratioInfo.ratio : null,
      decimal_is_exact: ratioInfo ? !!ratioInfo.decimal_is_exact : true,
      sign,
    }
  })

  const maxAbs = rawRows.reduce((acc, r) => Math.max(acc, Math.abs(r.numeric_value)), 0)
  const total = Number(attr.efficiency?.sum_display ?? attr.grand_coalition_value ?? 0)
  // Sort largest magnitude first, deterministic tie-break by event_id
  rawRows.sort((a, b) => Math.abs(b.numeric_value) - Math.abs(a.numeric_value) || a.event_id.localeCompare(b.event_id))

  return {
    rows: rawRows.map((r) => ({
      ...r,
      barWidthPct: contributionBarWidth(r.numeric_value, maxAbs),
      sharePct: total !== 0 ? (r.numeric_value / total) * 100 : 0,
    })),
    maxAbs,
    total,
  }
}

export function isNonBenchmarkError(err) {
  if (!err) return false
  const msg = String(err.message || err).toLowerCase()
  return err.status === 422 && (msg.includes('vbfa') || msg.includes('benchmark') || msg.includes('financial fields'))
}

// Validate a budget string before calling /best-coalition.
// Accepts non-negative plain decimals (e.g. "0", "3", "25.5", "1000000000000").
// Rejects empty, negative, NaN, Infinity, scientific garbage, and non-numeric input.
export function parseBudgetInput(raw) {
  const s = String(raw ?? '').trim()
  if (!s) return { ok: false, value: null, error: 'Enter a non-negative budget number.' }
  if (/^(nan|inf(inity)?|[+-]inf(inity)?)$/i.test(s)) {
    return { ok: false, value: null, error: 'Budget must be a finite number.' }
  }
  if (s.startsWith('-')) {
    return { ok: false, value: null, error: 'Budget cannot be negative.' }
  }
  if (!/^\d+(\.\d+)?$/.test(s)) {
    return { ok: false, value: null, error: 'Budget must be a plain non-negative decimal (digits and optional decimal point).' }
  }
  return { ok: true, value: s, error: null }
}

export function friendlyApiError(err) {
  if (!err) return 'Unknown error.'
  const msg = typeof err.message === 'string' && err.message ? err.message : String(err)
  const status = err.status
  if (status === 0) return `Could not reach the backend server. ${msg}`
  if (status === 401) return `Authentication required (401): please sign in again. (${msg})`
  if (status === 403) return `Email verification required (403): verify your email before accessing attribution. (${msg})`
  if (status === 409) return `No event log open (409): open an event log from Load Log or Dashboard first.`
  if (status === 404) return `Not found (404): ${msg}`
  return msg
}

export function isBestCoalitionMember(bestResult, eventId) {
  if (!bestResult || bestResult.status !== 'optimal' || !bestResult.best?.members) return false
  return bestResult.best.members.includes(eventId)
}

export function buildDownloadFilename(prefix, caseId, ext) {
  const safePrefix = String(prefix || 'export').replace(/[^a-zA-Z0-9_-]+/g, '-')
  const safeCase = String(caseId || 'case').replace(/[^a-zA-Z0-9_-]+/g, '_')
  const safeExt = String(ext || 'json').replace(/[^a-zA-Z0-9]+/g, '')
  return `${safePrefix}-${safeCase}.${safeExt}`
}

export function blockedPairsSummary(blockedDetails) {
  const pairs = new Set()
  const codes = new Set()
  for (const item of blockedDetails || []) {
    if (item?.reason_code) codes.add(item.reason_code)
    const srcPairs = (item?.unresolved_pairs?.length ? item.unresolved_pairs : item?.disagreeing_pairs) || []
    for (const pair of srcPairs) {
      if (Array.isArray(pair) && pair.length === 2) {
        pairs.add([...pair].sort().join(' / '))
      }
    }
  }
  return {
    pairs: [...pairs].sort(),
    reasonCodes: [...codes].sort(),
  }
}
