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
