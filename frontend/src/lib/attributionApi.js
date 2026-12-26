// src/lib/attributionApi.js
//
// Thin authenticated client for Member 3's endpoints (src/api/attribution_routes.py).
// Self-contained: it defines its own API_BASE and ApiError and reads the Firebase
// ID token from the signed-in user, so api.js and firebase.js stay unmodified.

import { limitsQuery } from './ledger.js'
import { firebaseAuth } from './firebase.js'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function getAuthHeaders(extra = {}) {
  const auth = firebaseAuth()
  if (!auth) return extra
  // Wait until Firebase has restored the saved sign-in (avoids a false 401 on first load).
  if (typeof auth.authStateReady === 'function') {
    try {
      await auth.authStateReady()
    } catch {
      /* fall through with whatever currentUser is */
    }
  }
  const user = auth.currentUser
  if (!user) return extra
  const token = await user.getIdToken()
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra
}

async function readError(res) {
  let detail = res.statusText
  try {
    const body = await res.json()
    detail = typeof body.detail === 'string' ? body.detail : detail
  } catch {
    /* ignore parse failure */
  }
  return new ApiError(detail, res.status)
}

async function fetchAuthJson(path) {
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: await getAuthHeaders() })
  } catch {
    throw new ApiError(
      `Could not reach the backend at ${API_BASE}. Is "uvicorn api.app:app" running?`,
      0
    )
  }
  if (!res.ok) throw await readError(res)
  return res.json()
}

async function fetchAuthText(path) {
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: await getAuthHeaders() })
  } catch {
    throw new ApiError(`Could not reach the backend at ${API_BASE}.`, 0)
  }
  if (!res.ok) throw await readError(res)
  return res.text()
}

function buildParams(limits, extra = {}) {
  const p = limits ? limitsQuery(limits) : new URLSearchParams()
  for (const [k, v] of Object.entries(extra)) {
    if (v !== null && v !== undefined && v !== '') p.set(k, String(v))
  }
  const qs = p.toString()
  return qs ? `?${qs}` : ''
}

export function getAttribution(caseId, limits) {
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/attribution${buildParams(limits)}`)
}

export function getCoalitions(caseId, limits) {
  return fetchAuthJson(
    `/api/cases/${encodeURIComponent(caseId)}/coalitions${buildParams(limits, { format: 'json' })}`
  )
}

export function getCoalitionsCsv(caseId, limits) {
  return fetchAuthText(
    `/api/cases/${encodeURIComponent(caseId)}/coalitions${buildParams(limits, { format: 'csv' })}`
  )
}

export function getEvidence(caseId, limits) {
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/evidence${buildParams(limits)}`)
}

// costs: optional { e2: '5000', e3: '1200' } -- with it the budget is an amount of money
export function getBestCoalition(caseId, budget, limits, costs = null) {
  const c = costs ? Object.entries(costs).map(([k, v]) => `${k}:${v}`).join(',') : null
  return fetchAuthJson(
    `/api/cases/${encodeURIComponent(caseId)}/best-coalition${buildParams(limits, { budget, costs: c })}`
  )
}

// What-if attribution under an order the user picked (never the official result unless it is the policy order)
export function getWhatIfAttribution(caseId, order, limits) {
  return fetchAuthJson(
    `/api/cases/${encodeURIComponent(caseId)}/attribution/what-if${buildParams(limits, { order: order.join(',') })}`
  )
}

export function getEvidencePacket(caseId, budget, limits) {
  return fetchAuthJson(
    `/api/cases/${encodeURIComponent(caseId)}/evidence-packet${buildParams(limits, { budget })}`
  )
}