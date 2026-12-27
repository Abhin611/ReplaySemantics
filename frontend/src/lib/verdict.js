// src/lib/verdict.js
//
// Pure helpers (no React) that turn the REAL stage 3-5 payloads of
// GET /api/cases/{id}/replay into what the UI shows. Kept framework-free so
// scripts/check-lib.mjs can test them against real API output with plain Node.
//
// Nothing here invents a verdict: if the payload says "not_applicable" (real
// VBFA events) every helper returns null / empty rather than a placeholder.

export const VERDICTS = {
  PASS: {
    badge: 'PASS',
    color: '#1a7f4c',
    meaning:
      'Every legitimate order of the corrections gives the same total, so the outcome is well-defined.',
  },
  POLICY_ORDERED: {
    badge: 'POLICY-ORDERED',
    color: '#92650a',
    meaning:
      'Different orders give different totals, but the policy fixes which order is authoritative, so the outcome is well-defined under that policy.',
  },
  BLOCKED: {
    badge: 'BLOCKED',
    color: '#b3261e',
    meaning:
      'Different orders give different totals and the policy does not say which is right. There is no defensible number, so attribution is withheld.',
  },
}

export const REASONS = {
  ORDERS_DISAGREE_NO_POLICY_ORDER:
    'The policy has no rule saying which of these corrections must be applied first.',
  POLICY_AND_STRUCTURE_CYCLE:
    'The policy order contradicts the order already fixed by the log.',
}

// 'POLICY_ORDERED' (API) -> 'POLICY-ORDERED' (StatusBadge key)
export function badgeStatus(classification) {
  return VERDICTS[classification]?.badge ?? null
}

export function isApplicable(result) {
  return result?.stage_5_verdict?.status === 'complete'
}

// One entry per order-sensitive pair, enriched with plain-English wording.
export function pairDetails(result) {
  if (!isApplicable(result)) return []
  return result.stage_4_policy_resolution?.pair_details ?? []
}

// id -> { kind, partners, correction }
//   kind: 'blocked' (in an unresolved order-sensitive pair), 'ordered' (order-sensitive but the
//         policy fixes it), 'independent' (its correction commutes with every other),
//         'exempt' (approved exception, identity correction), 'context' (no correction).
// Returns null for real VBFA results (nothing to colour).
export function buildNodeStatus(result) {
  if (!isApplicable(result)) return null
  const pairs = pairDetails(result)
  const worst = {}
  for (const p of pairs) {
    for (const id of [p.a, p.b]) {
      if (p.status === 'blocked') worst[id] = 'blocked'
      else if (worst[id] !== 'blocked') worst[id] = 'ordered'
    }
  }
  const groups = groupInfo(result)
  const out = {}
  for (const n of result.node_status ?? []) {
    let kind
    if (n.role === 'context') kind = 'context'
    else if (n.role === 'exempt') kind = 'exempt'
    else kind = worst[n.event_id] ?? 'independent'
    out[n.event_id] = {
      kind,
      partners: n.order_sensitive_with ?? [],
      correction: n.correction_id ?? null,
      group: groups.byId[n.event_id] ?? null,
    }
  }
  return out
}

const GROUP_COLORS = ['#7c3aed', '#0891b2', '#db2777', '#4d7c0f', '#ea580c']
const ALONE_COLOR = '#64748b'

// The independent groups the checker found. Events in one group affect each other (directly or through another event);
// an event in no such group stands alone. { shared: [{label, color, ids}], alone: [id], byId: id -> {label, color} }
export function groupInfo(result) {
  const all = isApplicable(result) ? result.stage_3_confluence_checks?.groups ?? [] : []
  const shared = all.filter((g) => g.length > 1)
    .map((ids, i) => ({ label: `Group ${i + 1}`, color: GROUP_COLORS[i % GROUP_COLORS.length], ids }))
  const alone = all.filter((g) => g.length === 1).flat()
  const byId = Object.fromEntries(alone.map((id) => [id, { label: 'alone', color: ALONE_COLOR }]))
  for (const g of shared) for (const id of g.ids) byId[id] = { label: g.label, color: g.color }
  return { shared, alone, aloneColor: ALONE_COLOR, byId }
}

// "Group 1 has 6 events that affect each other; 10 events stand alone."
export function groupSentence(result) {
  const { shared, alone } = groupInfo(result)
  const parts = shared.map((g) => `${g.label} has ${g.ids.length} events that affect each other`)
  if (alone.length) parts.push(`${alone.length} event${alone.length === 1 ? ' stands' : 's stand'} alone`)
  if (!parts.length) return ''
  const how = result.stage_3_confluence_checks.split ? ' Each group was checked on its own and the results were added up.' : ''
  return `${parts.join('; ')}.${how}`
}

export const NODE_KIND_STYLE = {
  blocked: { border: '#b3261e', bg: '#fbe4e2', text: '#7a1a14', label: 'order-sensitive · blocked' },
  ordered: { border: '#92650a', bg: '#fdf1d8', text: '#6b4a08', label: 'order-sensitive · policy-ordered' },
  independent: { border: '#2563eb', bg: '#eaf1ff', text: '#1e3a8a', label: 'order-independent' },
  exempt: { border: '#8a97a3', bg: '#f4f6f8', text: '#5c6b7a', label: 'approved exception' },
  context: { border: '#c2cad2', bg: '#ffffff', text: '#8a97a3', label: 'context (no correction)' },
}

export function correctionLabel(id) {
  if (!id) return null
  return id.replace(/_correction$/, '').replace(/_/g, ' ')
}

// "Fixing E1 (discount) and E2 (tax) in different orders gives different totals ..."
export function pairSentence(pair, nodeStatus, lookup = {}) {
  const name = (id) => {
    const c = correctionLabel(nodeStatus?.[id]?.correction)
    return c ? `${id} (${c})` : `${id}${lookup[id] ? ` (${lookup[id]})` : ''}`
  }
  const noEffect = pair.swap_difference != null && Number(pair.swap_difference) === 0
  const base = noEffect
    ? `Swapping ${name(pair.a)} and ${name(pair.b)} changes no value.`
    : `Running ${name(pair.a)} and ${name(pair.b)} in different orders gives different totals.`
  if (pair.status === 'policy_ordered') {
    return pair.policy_first
      ? `${base} The policy applies ${pair.policy_first} first.`
      : `${base} The policy fixes the order.`
  }
  return `${base} ${REASONS[pair.reason_code] ?? 'The policy does not resolve it.'}`
}

// Rows for the coalition-value table: every subset with its verdict and v(S) ("withheld" if BLOCKED).
export function subsetRows(result) {
  if (!isApplicable(result)) return []
  const values = result.stage_5_verdict.coalition_values ?? {}
  return (result.stage_3_confluence_checks?.subsets ?? [])
    .map((s) => ({
      key: s.key,
      subset: s.subset,
      verdict: s.verdict,
      agree: s.agree,
      orderUsed: s.order_used,
      value: values[s.key] ?? null,
    }))
    .sort((a, b) => a.subset.length - b.subset.length || a.key.localeCompare(b.key))
}

// Net after each step of the full replay, with the observed net as step 0.
// Plain-English account of how the observed (as-posted) total came about, from the
// `observed_breakdown` the backend sends with every replay:
//   net = (gross - discounts + tax) x fx_rate + adjustments + posted rounding difference.
// Parts that are zero (or an fx rate of 1) are left out so the sentence stays short.
// Works for any case; falls back to a generic sentence if the backend sent no breakdown.
export function observedExplanation(b, fmt = (x) => String(x)) {
  const generic = 'The case total exactly as it was posted in the ERP, before any correction is applied.'
  if (!b || b.gross == null) return generic
  const n = (x) => Number(x)
  const isZero = (x) => x == null || n(x) === 0
  const parts = [`Gross value ${fmt(b.gross)} (unit price × quantity)`]
  if (!isZero(b.discount)) parts.push(`less discounts ${fmt(b.discount)}`)
  if (!isZero(b.tax)) parts.push(`plus tax ${fmt(b.tax)}`)
  if (b.fx_rate != null && n(b.fx_rate) !== 1) parts.push(`converted at fx rate ${n(b.fx_rate)}`)
  if (!isZero(b.adjustment)) parts.push(`${n(b.adjustment) > 0 ? 'plus' : 'less'} adjustments ${fmt(Math.abs(n(b.adjustment)))}`)
  if (!isZero(b.rounding_adj)) parts.push(`${n(b.rounding_adj) > 0 ? 'plus' : 'less'} posted rounding ${fmt(Math.abs(n(b.rounding_adj)))}`)
  return `As posted: ${parts.join(', ')}. Stages below correct these inputs one event at a time.`
}

export function traceSteps(replay) {
  if (!replay) return []
  const steps = [{ index: 0, nodeId: null, net: replay.observed_net, loss: replay.observed_loss ?? null, changed: [], applied: true, calculation: replay.observed_calculation ?? null }]
  for (const s of replay.trace ?? []) {
    steps.push({
      index: s.index + 1,
      nodeId: s.node_id,
      net: s.net_after,
      loss: s.loss_after ?? null,
      changed: s.changed ?? [],
      applied: s.applied,
      reason: s.noop_reason,
      calculation: s.calculation ?? null,
    })
  }
  return steps
}
