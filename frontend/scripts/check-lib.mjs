// Plain-Node checks for the pure UI logic (src/lib/verdict.js) -- no test runner needed:
//   node scripts/check-lib.mjs                      # built-in samples
//   node scripts/check-lib.mjs payloads.json        # + real API payloads (see below)
// payloads.json = { "<case_id>": <GET /api/cases/{id}/replay response>, ... }
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fullGraphLimits, ocelRows } from '../src/lib/flow.js'
import { auditCsv } from '../src/lib/audit.js'
import { newAlerts } from '../src/lib/alerts.js'
import { compareReportText, limitsBody, toggleId } from '../src/lib/history.js'
import {
  badgeStatus, buildNodeStatus, isApplicable, pairDetails, pairSentence, subsetRows, traceSteps, correctionLabel, observedExplanation,
  groupInfo, groupSentence,
} from '../src/lib/verdict.js'
import {
  scenarioPath, parseScenarioParams, formatPrecise, formatSigned, direction, shapleyRows, orderLabel,
  unionEvents, togglePair, samePair, MAX_SCENARIO_EVENTS, buildFlow, formatSignedFine,
} from '../src/lib/scenario.js'

import {
  classLabel, limitsQuery, lossShares, toggleSwap, partialNotice, pairBadge, cleanEdits, hopProfileText, CLASS_LABEL, rankSituations, isOverBilled,
} from '../src/lib/ledger.js'
import {
  verdictDisplayLabel, isAttributionWithheld, formatAttributionAmount, formatSignedAttribution,
  contributionBarWidth, buildAttributionRows, isNonBenchmarkError, parseBudgetInput,
  friendlyApiError, isBestCoalitionMember, buildDownloadFilename, blockedPairsSummary,
} from '../src/lib/attributionHelpers.js'
import { layoutGraph } from '../src/lib/graphLayout.js'

let checks = 0
const ok = (cond, msg) => { assert.ok(cond, msg); checks++ }
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++ }

// ---- built-in samples ----------------------------------------------------------------------
eq(badgeStatus('POLICY_ORDERED'), 'POLICY-ORDERED')
eq(badgeStatus('BLOCKED'), 'BLOCKED')
eq(badgeStatus('nonsense'), null)
eq(correctionLabel('discount_correction'), 'discount')
eq(correctionLabel(null), null)

// Stage 0 description: zero parts and fx 1 are left out; missing breakdown falls back
const bd = { gross: '100', discount: '10', tax: '9', fx_rate: '1', adjustment: '0', rounding_adj: '-0.1', net: '98.9' }
const txt = observedExplanation(bd, (x) => String(x))
ok(txt.includes('Gross value 100') && txt.includes('less discounts 10') && txt.includes('plus tax 9'), 'stage 0 text names the parts')
ok(txt.includes('less posted rounding 0.1') && !txt.includes('fx rate') && !txt.includes('adjustments'), 'zero / identity parts omitted')
ok(observedExplanation({ ...bd, fx_rate: '1.25', adjustment: '2' }).includes('fx rate 1.25'), 'fx shown when not 1')
ok(observedExplanation(undefined).startsWith('The case total exactly as it was posted'), 'fallback without breakdown')

// traceSteps carries the written-out calculation of every stage
const calcReplay = { observed_net: '10', observed_calculation: { rows: [{ key: 'net', value: '10' }] },
  trace: [{ node_id: 'e1', net_after: '12', applied: true, changed: [], calculation: { rows: [{ key: 'net', value: '12' }] } }] }
const cs = traceSteps(calcReplay)
ok(cs[0].calculation.rows[0].value === '10' && cs[1].calculation.rows[0].value === '12', 'steps carry their calculation')

const vbfa = { stage_5_verdict: { status: 'not_applicable', message: 'n/a' } }
ok(!isApplicable(vbfa) && !isApplicable(null))
eq(buildNodeStatus(vbfa), null, 'real VBFA data gets no verdict colouring')
eq(pairDetails(vbfa), [])
eq(subsetRows(vbfa), [])

const sample = {
  stage_3_confluence_checks: { status: 'complete', subsets: [
    { key: 'e1,e2', subset: ['e1', 'e2'], verdict: 'BLOCKED', agree: false, order_used: null },
    { key: '', subset: [], verdict: 'PASS', agree: true, order_used: [] },
    { key: 'e1', subset: ['e1'], verdict: 'PASS', agree: true, order_used: ['e1'] },
  ] },
  stage_4_policy_resolution: { pair_details: [
    { a: 'e1', b: 'e2', status: 'blocked', reason_code: 'ORDERS_DISAGREE_NO_POLICY_ORDER', policy_first: null },
    { a: 'e2', b: 'e3', status: 'policy_ordered', policy_first: 'e2' },
  ] },
  stage_5_verdict: { status: 'complete', coalition_values: { '': '0', e1: '5.00', 'e1,e2': null } },
  node_status: [
    { event_id: 'e1', role: 'effective', correction_id: 'discount_correction', order_sensitive_with: ['e2'] },
    { event_id: 'e2', role: 'effective', correction_id: 'tax_correction', order_sensitive_with: ['e1', 'e3'] },
    { event_id: 'e3', role: 'effective', correction_id: 'rounding_correction', order_sensitive_with: ['e2'] },
    { event_id: 'e4', role: 'effective', correction_id: 'price_correction', order_sensitive_with: [] },
    { event_id: 'e5', role: 'exempt', correction_id: 'discount_correction', order_sensitive_with: [] },
    { event_id: 'c1', role: 'context', correction_id: null, order_sensitive_with: [] },
  ],
}
const ns = buildNodeStatus(sample)
eq(Object.fromEntries(Object.entries(ns).map(([k, v]) => [k, v.kind])),
  { e1: 'blocked', e2: 'blocked', e3: 'ordered', e4: 'independent', e5: 'exempt', c1: 'context' },
  'a node in any blocked pair is blocked, even if another of its pairs is policy-ordered')
// independent groups: shared groups get their own colour, events that stand alone share a neutral one
const grouped = { ...sample, stage_3_confluence_checks: { ...sample.stage_3_confluence_checks, split: true, groups: [['e1', 'e2', 'e3'], ['e4']] } }
const gi = groupInfo(grouped)
eq(gi.shared.map((g) => [g.label, g.ids.length]), [['Group 1', 3]], 'one shared group')
eq(gi.alone, ['e4'], 'e4 stands alone')
const gs = buildNodeStatus(grouped)
ok(gs.e1.group.label === 'Group 1' && gs.e4.group.label === 'alone' && gs.e1.group.color !== gs.e4.group.color, 'nodes carry their group')
ok(gs.c1.group === null && ns.e1.group === null, 'context events and old payloads have no group')
eq(groupSentence(grouped), 'Group 1 has 3 events that affect each other; 1 event stands alone. Each group was checked on its own and the results were added up.')
eq(groupSentence(vbfa), '')
const rows = subsetRows(sample)
eq(rows.map((r) => r.key), ['', 'e1', 'e1,e2'], 'subsets sorted by size')
eq(rows.map((r) => r.value), ['0', '5.00', null], 'BLOCKED subset keeps value null (never a number)')
ok(pairSentence(sample.stage_4_policy_resolution.pair_details[0], ns).includes('no rule'))
ok(pairSentence(sample.stage_4_policy_resolution.pair_details[1], ns).includes('applies e2 first'))

const steps = traceSteps({ observed_net: '10', trace: [
  { index: 0, node_id: 'e1', net_after: '12', applied: true, changed: [{}] },
  { index: 1, node_id: 'e2', net_after: '12', applied: false, noop_reason: 'exempt', changed: [] },
] })
eq(steps.map((s) => [s.index, s.nodeId, s.net]), [[0, null, '10'], [1, 'e1', '12'], [2, 'e2', '12']])
eq(traceSteps(null), [])

// ---- scenario helpers ---------------------------------------------------------------------
eq(scenarioPath('RSC-1', ['e2', 'e1']), '/scenario?case=RSC-1&subset=e1%2Ce2')
eq(scenarioPath('RSC-1', ['e1', 'e2'], ['e2', 'e1']), '/scenario?case=RSC-1&subset=e1%2Ce2&order=e2%2Ce1')
{
  const parsed = parseScenarioParams(new URLSearchParams('case=RSC-1&subset=e1,e2&order=e2,e1'))
  eq(parsed, { caseId: 'RSC-1', subset: ['e1', 'e2'], order: ['e2', 'e1'], limits: null })
  eq(parseScenarioParams(new URLSearchParams('')), { caseId: null, subset: [], order: [], limits: null })
  // the path the console builds round-trips through the page's parser
  const rt = parseScenarioParams(new URLSearchParams(scenarioPath('RSC-9', ['e3', 'e1']).split('?')[1]))
  eq(rt, { caseId: 'RSC-9', subset: ['e1', 'e3'], order: [], limits: null })
}
eq(orderLabel(['e1', 'e2']), 'e1 → e2')
// ---- history helpers ----
eq(limitsBody({ maxEvents: 7, minEvents: 7, maxHops: 3 }), { max_events: 7, min_events: 7, max_hops: 3 })
eq(limitsBody({ maxEvents: '', minEvents: 3, maxHops: 2 }), { max_events: null, min_events: 3, max_hops: 2 })
eq(limitsBody(null), undefined)
eq(toggleId([1, 3], 2), [1, 3, 2])
eq(toggleId([1, 3], 1), [3])
{
  const text = compareReportText({
    columns: [
      { seq: 1, title: 'Swapped e3 → e4', log_label: 'L', case_id: 'C', created_at: 't', verdict: 'POLICY_ORDERED', order: ['e3', 'e4'], total: '906570', loss: '1', total_vs_first: '0', outcomes: [] },
      { seq: 3, title: 'Ran case', log_label: 'L', case_id: 'D', created_at: 't', verdict: null, order: [], total: null, loss: null, total_vs_first: null, outcomes: [{ label: 'o', total: '2', loss: '3' }] },
    ],
    findings: ['A finding.'],
  })
  assert.ok(text.includes('Actions: 1, 3') && text.includes('906,570.00') && text.includes('Order: n/a') && text.includes('- A finding.') && text.includes('o: total 2.00, loss 3.00'))
}
// ---- flow helpers (full graph on first run, OCEL table rows) ----
eq(fullGraphLimits({ full_graph: { max_hops: 4, max_events: 7, min_events: 7 } }), { maxHops: 4, maxEvents: 7, minEvents: 7 })
eq(fullGraphLimits(null).maxEvents, null)
eq(ocelRows(null), [])
eq(ocelRows({ ocel_table: { rows: [{ id: 'e1' }] }, reference_node: { lines: [{ label: 'Tax rate', text: '28%' }] } }).map((r) => r.id), ['REF', 'e1'])
eq(formatPrecise('1234567.5'), '1,234,567.50')
eq(formatPrecise('0.0023928960'), '0.002393', 'sub-cent amounts are never rounded to 0.00')
eq(formatPrecise('0'), '0.00')
eq(formatPrecise(null), '—')
eq(formatSigned('-176650.94'), '−176,650.94')
eq(formatSigned('20850.6'), '+20,850.60')
eq(formatSigned('0.000'), '0.00')
eq([direction('-1'), direction('2'), direction('0')], ['down', 'up', 'flat'])
{
  const rows = shapleyRows({ status: 'ok', v_of_subset: '100', values: { e1: '25', e2: '75' } })
  eq(rows.map((r) => [r.id, r.share]), [['e2', 0.75], ['e1', 0.25]], 'largest share first')
  eq(shapleyRows({ status: 'withheld', values: null }), [], 'withheld Shapley yields no rows')
  eq(shapleyRows(null), [])
}
const tl = traceSteps({ observed_net: '10', observed_loss: '5', trace: [{ index: 0, node_id: 'e1', net_after: '12', loss_after: '3', changed: [], applied: true }] })
eq(tl.map((x) => x.loss), ['5', '3'], 'step losses carried through when the payload has them')
eq(traceSteps({ observed_net: '10', trace: [{ index: 0, node_id: 'e1', net_after: '12', changed: [], applied: true }] }).map((x) => x.loss), [null, null])

// ---- selecting several pairs ----------------------------------------------------------------
{
  const p12 = { a: 'e1', b: 'e2' }, p23 = { a: 'e2', b: 'e3' }, p45 = { a: 'e4', b: 'e5' }
  eq(unionEvents([]), [], 'no pairs -> no events')
  eq(unionEvents([p12]), ['e1', 'e2'])
  eq(unionEvents([p12, p23]), ['e1', 'e2', 'e3'], 'a shared event is counted once')
  eq(unionEvents([p45, p12]), ['e1', 'e2', 'e4', 'e5'], 'sorted')
  eq(unionEvents(undefined), [])
  ok(samePair(p12, { a: 'e1', b: 'e2', extra: 1 }) && !samePair(p12, p23))
  eq(togglePair([], p12), [p12], 'toggle adds')
  eq(togglePair([p12, p23], p12), [p23], 'toggle removes')
  eq(togglePair([p12], p23), [p12, p23], 'toggle keeps others')
  eq(MAX_SCENARIO_EVENTS, 6, 'mirrors the backend cap (src/replay_core/scenario.py)')
  // the path the console builds for a multi-pair run round-trips through the page's parser
  const path = scenarioPath('RSC-9', unionEvents([p23, p12]))
  eq(parseScenarioParams(new URLSearchParams(path.split('?')[1])).subset, ['e1', 'e2', 'e3'])
}

// ---- real payloads from the backend ---------------------------------------------------------
if (process.argv[2]) {
  const payloads = JSON.parse(readFileSync(process.argv[2], 'utf8'))
  let blocked = 0, ordered = 0, pass = 0, vb = 0
  for (const [cid, r] of Object.entries(payloads)) {
    if (!isApplicable(r)) { vb++; eq(buildNodeStatus(r), null, cid); continue }
    const st = buildNodeStatus(r)
    const v = r.stage_5_verdict
    const kinds = new Set(Object.values(st).map((x) => x.kind))
    ok(Object.keys(st).length === r.node_status.length, `${cid}: every node classified`)
    ok(badgeStatus(v.classification), `${cid}: known verdict`)
    // colouring must agree with the case verdict
    eq(kinds.has('blocked'), v.classification === 'BLOCKED', `${cid}: blocked nodes iff BLOCKED`)
    if (v.classification === 'POLICY_ORDERED') ok(kinds.has('ordered'), `${cid}: ordered nodes`)
    if (v.classification === 'PASS') ok(!kinds.has('ordered') && !kinds.has('blocked'), `${cid}: PASS has no sensitive nodes`)
    // pairs: every sentence renders; BLOCKED subsets never carry a number
    for (const p of pairDetails(r)) ok(pairSentence(p, st).length > 20, `${cid}: sentence`)
    for (const row of subsetRows(r)) ok((row.verdict === 'BLOCKED') === (row.value === null), `${cid}/${row.key}: value iff not BLOCKED`)
    const t = traceSteps(v.replay_of_all_corrections)
    ok(t.length >= 2 && t[0].net === v.replay_of_all_corrections.observed_net, `${cid}: trace starts at observed`)
    if (v.replay_of_all_corrections.order_is_authoritative) ok(v.replay_of_all_corrections.reaches_compliant_net, `${cid}: authoritative replay reaches compliant net`)
    if (v.classification === 'BLOCKED') blocked++; else if (v.classification === 'POLICY_ORDERED') ordered++; else pass++
  }
  console.log(`real payloads: ${blocked} BLOCKED, ${ordered} POLICY_ORDERED, ${pass} PASS, ${vb} real VBFA`)
}

// ---- propagation overlay (buildFlow) ------------------------------------------------------------
{
  const inf = {
    order: ['e7', 'e6', 'e4'],
    steps: [
      { node_id: 'e7', delta_net: '537.12', affects: [{ node_id: 'e6', gap: '72.5088', field: 'amount', relation: 'pending' }, { node_id: 'e1', gap: '-0.02288', field: 'adj', relation: 'not_in_change' }] },
      { node_id: 'e6', delta_net: '343.39', affects: [{ node_id: 'e4', gap: '45.717', field: 'amount', relation: 'pending' }] },
      { node_id: 'e4', delta_net: '44.03', affects: [{ node_id: 'e1', gap: '-0.03408', field: 'adj', relation: 'not_in_change' }] },
    ],
  }
  ok(buildFlow(inf, null, 'e8') === null, 'no step -> no overlay')
  ok(buildFlow(inf, 'e9', 'e8') === null, 'unknown node -> no overlay')
  const f = buildFlow(inf, 'e6', 'e8')
  eq(f.nodes.e7.state, 'done', 'corrected earlier')
  eq(f.nodes.e6.state, 'active', 'current step')
  eq(f.nodes.e4.state, 'queued', 'corrected later')
  eq(f.nodes.e4.affected.relation, 'pending', 'dependent of e6 is affected')
  eq(f.nodes.e8.state, 'target', 'target gets the total change')
  eq(f.edges.length, 2, 'one arrow per dependent plus one to the total')
  eq(formatSignedFine('-0.02288'), '−0.0229', 'fine format keeps 4 decimals')
  eq(formatSignedFine('45.717'), '+45.717')
}

// ---- Replay Analysis (corrected-ledger view): src/lib/ledger.js ----------------------------------
eq(classLabel('SWAP_ONLY'), 'Swap only')
eq(classLabel('BOTH'), 'Swap and edit')
eq(classLabel(null), '—')
eq(Object.keys(CLASS_LABEL).length, 4)
eq(limitsQuery().toString(), 'min_events=3&max_hops=3', 'default: no event cap, 3 hops')
eq(limitsQuery({ maxEvents: 5, minEvents: 2, maxHops: 4 }).toString(), 'max_events=5&min_events=2&max_hops=4')
eq(limitsQuery({ maxEvents: '' }).has('max_events'), false, 'a blank max_events means no limit')
eq(lossShares({ realised_loss: '100', loss_from_stale_amounts: '100', loss_from_inputs: '0' }), { stale: 100, inputs: 0 })
eq(lossShares({ realised_loss: '200', loss_from_stale_amounts: '50', loss_from_inputs: '150' }), { stale: 25, inputs: 75 })
eq(lossShares({ realised_loss: '0' }), { stale: 0, inputs: 0 })
eq(toggleSwap(['e1'], 'e2'), ['e1', 'e2'], 'click order is the re-derive order')
eq(toggleSwap(['e1', 'e2'], 'e1'), ['e2'])
eq(partialNotice({ complete: true }), null)
const pn = partialNotice({ complete: false, partial_reasons: ['x'], suggestion: { max_hops: 5 }, dropped: [{ event_id: 'e9' }] })
eq(pn.suggestedHops, 5); eq(pn.dropped, ['e9']); eq(pn.reasons, ['x'])
eq(pairBadge({ blocked: true }).tone, 'blocked')
eq(pairBadge({ blocked: false, authoritative_order: ['e1', 'e2'], rules: ['CO-03'] }).text, 'e1 then e2 (CO-03)')
eq(cleanEdits({ e1: { unit_price: '10', x: '' }, e2: { rate: '' } }), { e1: { unit_price: '10' } }, 'blank fields are dropped')
eq(hopProfileText({ rows: [{ hop: 1, events: 2, active: 1 }, { hop: 2, events: 0, active: 0 }] }), 'hop 1: 2 (1 correctable)')

// ---- Attribution helpers (Member 3): src/lib/attributionHelpers.js -------------------------------
{
  eq(verdictDisplayLabel('POLICY_ORDERED'), 'POLICY-ORDERED')
  eq(verdictDisplayLabel('BLOCKED'), 'BLOCKED')
  eq(verdictDisplayLabel('PASS'), 'PASS')
  eq(verdictDisplayLabel(null), null)
  ok(isAttributionWithheld(null), 'null payload is withheld')
  ok(isAttributionWithheld({ verdict: { attribution_allowed: false }, attribution: { status: 'withheld' } }), 'BLOCKED is withheld')
  ok(!isAttributionWithheld({ verdict: { attribution_allowed: true }, attribution: { status: 'valid', values_display: { e1: '10.000000' } } }), 'valid payload is not withheld')
  eq(formatAttributionAmount(null), '—')
  eq(formatAttributionAmount('0.0005'), '0.0005', 'sub-cent preserved')
  eq(formatSignedAttribution('-25'), '−25.00')
  eq(formatSignedAttribution('0'), '0.00')
  eq(formatSignedAttribution('12.5'), '+12.50')
  eq(contributionBarWidth(0, 100), 0, 'zero contribution bar is 0')
  eq(contributionBarWidth(50, 0), 0, 'all-zero maxAbs gives 0 width')
  eq(contributionBarWidth(-50, 100), 50, 'negative bar uses abs magnitude')

  // Negative and zero contributions handled without assuming rows[0] is positive
  const mixedPayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    player_metadata: [
      { event_id: 'e1', activity: 'Discount', exempt: false },
      { event_id: 'e2', activity: 'Tax', exempt: false },
      { event_id: 'e3', activity: 'Exempt', exempt: true },
    ],
    attribution: {
      status: 'valid',
      players: ['e1', 'e2', 'e3'],
      values: { e1: '-25', e2: '95', e3: '0' },
      values_display: { e1: '-25.000000', e2: '95.000000', e3: '0.000000' },
      values_exact: {
        e1: { ratio: '-25/1', decimal_is_exact: true },
        e2: { ratio: '95/1', decimal_is_exact: true },
        e3: { ratio: '0/1', decimal_is_exact: true },
      },
      efficiency: { holds: true, sum_display: '70.000000' },
    },
  }
  const built = buildAttributionRows(mixedPayload)
  eq(built.maxAbs, 95, 'maxAbs across signed values')
  eq(built.rows.map((r) => r.event_id), ['e2', 'e1', 'e3'], 'sorted by magnitude')
  eq(built.rows[0].sign, 'positive')
  eq(built.rows[1].sign, 'negative')
  eq(built.rows[2].sign, 'zero')
  eq(buildAttributionRows({ verdict: { attribution_allowed: false }, attribution: { status: 'withheld' } }).rows, [], 'blocked returns empty rows')
  ok(isNonBenchmarkError({ status: 422, message: 'VBFA has no financial fields' }))
  ok(!isNonBenchmarkError({ status: 404, message: 'Not found' }))

  // Phase 4 hardening: budget validation, bar scaling extremes, sorting stability, friendly errors, downloads, pairs
  ok(!parseBudgetInput('').ok, 'empty budget rejected')
  ok(!parseBudgetInput('   ').ok, 'whitespace budget rejected')
  ok(!parseBudgetInput('-5').ok, 'negative budget rejected')
  ok(!parseBudgetInput('NaN').ok, 'NaN budget rejected')
  ok(!parseBudgetInput('Infinity').ok, 'Infinity budget rejected')
  ok(!parseBudgetInput('abc').ok, 'non-numeric budget rejected')
  eq(parseBudgetInput('0'), { ok: true, value: '0', error: null })
  eq(parseBudgetInput('25.50'), { ok: true, value: '25.50', error: null })
  eq(parseBudgetInput('1000000000000'), { ok: true, value: '1000000000000', error: null })

  // All-zero, all-negative, single player, huge/tiny scaling
  const zeroPayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    attribution: {
      status: 'valid', players: ['e1', 'e2'],
      values: { e1: '0', e2: '0' }, values_display: { e1: '0.000000', e2: '0.000000' },
      efficiency: { holds: true, sum_display: '0.000000' },
    },
  }
  const zb = buildAttributionRows(zeroPayload)
  eq(zb.maxAbs, 0)
  eq(zb.rows.map((r) => r.barWidthPct), [0, 0], 'all-zero bars stay 0')

  const negPayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    attribution: {
      status: 'valid', players: ['e2', 'e1'],
      values: { e1: '-10', e2: '-40' }, values_display: { e1: '-10.000000', e2: '-40.000000' },
      efficiency: { holds: true, sum_display: '-50.000000' },
    },
  }
  const nb = buildAttributionRows(negPayload)
  eq(nb.maxAbs, 40)
  eq(nb.rows.map((r) => r.event_id), ['e2', 'e1'])
  eq(nb.rows[0].barWidthPct, 100)
  eq(nb.rows[1].barWidthPct, 25)

  const singlePayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    attribution: {
      status: 'valid', players: ['e1'],
      values: { e1: '1000000000000' }, values_display: { e1: '1000000000000.000000' },
      efficiency: { holds: true, sum_display: '1000000000000.000000' },
    },
  }
  eq(buildAttributionRows(singlePayload).rows[0].barWidthPct, 100, 'huge single value scales to 100%')

  const tinyPayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    attribution: {
      status: 'valid', players: ['e1', 'e2'],
      values: { e1: '0.000001', e2: '1000000' }, values_display: { e1: '0.000001', e2: '1000000.000000' },
      efficiency: { holds: true, sum_display: '1000000.000001' },
    },
  }
  eq(buildAttributionRows(tinyPayload).rows[1].barWidthPct, 2, 'tiny non-zero bar clamped to visible min 2%')

  // Sorting stability on ties
  const tiePayload = {
    verdict: { attribution_allowed: true, classification: 'PASS' },
    attribution: {
      status: 'valid', players: ['e3', 'e1', 'e2'],
      values: { e1: '10', e2: '-10', e3: '10' },
      values_display: { e1: '10.000000', e2: '-10.000000', e3: '10.000000' },
      efficiency: { holds: true, sum_display: '10.000000' },
    },
  }
  eq(buildAttributionRows(tiePayload).rows.map((r) => r.event_id), ['e1', 'e2', 'e3'], 'tie-break sorted by event_id')

  // Helpers: best coalition membership, filename sanitization, friendly errors, blocked pairs summary
  ok(isBestCoalitionMember({ status: 'optimal', best: { members: ['e1', 'e3'] } }, 'e1'))
  ok(!isBestCoalitionMember({ status: 'optimal', best: { members: ['e1', 'e3'] } }, 'e2'))
  ok(!isBestCoalitionMember({ status: 'withheld', best: null }, 'e1'))
  eq(buildDownloadFilename('evidence packet', 'RSC-2026/00001', '.json'), 'evidence-packet-RSC-2026_00001.json')
  ok(friendlyApiError({ status: 401, message: 'bad' }).includes('401'))
  ok(friendlyApiError({ status: 403, message: 'verify' }).includes('403'))
  ok(friendlyApiError({ status: 409, message: 'no log' }).includes('409'))
  ok(friendlyApiError({ status: 404, message: 'missing' }).includes('404'))
  ok(friendlyApiError({ status: 0, message: 'down' }).includes('Could not reach'))
  eq(
    blockedPairsSummary([
      { reason_code: 'ORDERS_DISAGREE_NO_POLICY_ORDER', unresolved_pairs: [['e2', 'e1']] },
      { reason_code: 'ORDERS_DISAGREE_NO_POLICY_ORDER', disagreeing_pairs: [['e1', 'e2'], ['e3', 'e4']] },
      { reason_code: 'ORDERS_DISAGREE_NO_POLICY_ORDER', unresolved_pairs: [], disagreeing_pairs: [['e5', 'e6']] },
    ]),
    { pairs: ['e1 / e2', 'e3 / e4', 'e5 / e6'], reasonCodes: ['ORDERS_DISAGREE_NO_POLICY_ORDER'] },
    'blockedPairsSummary deduplicates and falls back when unresolved_pairs is empty'
  )

  // layoutGraph 5-arg vs 6-arg strict no-op when bestCoalitionIds absent
  const sampleGraph = {
    nodes: [
      { id: 'e1', hop: 1, is_target: false },
      { id: 'e2', hop: 0, is_target: true },
    ],
    edges: [{ source: 'e2', target: 'e1' }],
  }
  const lg5 = layoutGraph(sampleGraph, null, null, null, null)
  eq(layoutGraph(sampleGraph, null, null, null, null, null), lg5, 'layoutGraph null bestCoalitionIds is strict no-op')
  eq(layoutGraph(sampleGraph, null, null, null, null, undefined), lg5, 'layoutGraph undefined bestCoalitionIds is strict no-op')
  const lgBest = layoutGraph(sampleGraph, null, null, null, null, ['e1'])
  ok(lgBest.nodes[0].data.node.inBestCoalition === true, 'best coalition member marked')
  ok(!lgBest.nodes[1].data.node.inBestCoalition, 'non-member not marked')
  ok(!lg5.nodes[0].style, 'no outline style when bestCoalitionIds absent')
}

// ---- ranks of the situations by loss (1 = lowest loss) ----
{
  const sit = (n, loss) => ({ n, analysis: loss === null ? null : { totals: { realised_loss: loss } } })
  eq(rankSituations([sit(1, '300'), sit(2, '100.001'), sit(3, '100.00'), sit(4, null), sit(5, '200')]), { 1: 3, 2: 1, 3: 1, 5: 2 }, 'equal losses share a rank; no analysis, no rank')
  eq(rankSituations([]), {})
  const bill = (posted) => ({ analysis: { totals: { posted_total: posted, compliant_total: '100.00' } } })
  eq([bill('100.01'), bill('100.00'), bill('99'), {}].map(isOverBilled), [true, false, false, false], 'billed above the compliant total')
}

// ---- audit log export and bell alerts ----
{
  const row = { created_at: '2026-12-28T10:00:00+00:00', event: 'RUN_SAVED', detail: 'He said "go", then e3', case_id: 'C1', log_label: '=HYPERLINK("x")' }
  const lines = auditCsv([row], { RUN_SAVED: 'Saved a run' }).trimEnd().split('\r\n')
  eq(lines.length, 2, 'a header and one line')
  eq(lines[1], '"2026-12-28T10:00:00+00:00","Saved a run","He said ""go"", then e3","C1","\'=HYPERLINK(""x"")"', 'quotes doubled, formulas kept as text')
  const runs = [{ id: 1, created_at: '3', snapshot: { verdict: 'BLOCKED' } }, { id: 2, created_at: '3', snapshot: { verdict: 'PASS' } }, { id: 3, created_at: '1', snapshot: { verdict: 'BLOCKED' } }]
  eq(['all', 'blocked', 'none'].map((c) => newAlerts(runs, '2', c).map((a) => a.id)), [[1, 2], [1], []], 'the bell counts what Settings asks for')
}

console.log(`lib checks passed (${checks} assertions)`)
