// src/lib/attributionApi.js
//
// Thin authenticated client for Member 3's endpoints (src/api/attribution_routes.py).
// Reuses the same Firebase token provider pattern via api.js's API_BASE/ApiError and
// firebase auth currentUser token lookup without modifying api.js.

import { API_BASE, ApiError } from './api.js'
import { limitsQuery } from './ledger.js'
import { auth } from './firebase.js'

async function getAuthHeaders(extra = {}) {
  const user = auth?.currentUser
  if (!user) return extra
  const token = await user.getIdToken()
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra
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
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body.detail || detail
    } catch {
      /* ignore parse failure */
    }
    throw new ApiError(detail, res.status)
  }
  return res.json()
}

async function fetchAuthText(path) {
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: await getAuthHeaders() })
  } catch {
    throw new ApiError(`Could not reach the backend at ${API_BASE}.`, 0)
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body.detail || detail
    } catch {
      /* ignore parse failure */
    }
    throw new ApiError(detail, res.status)
  }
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
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/coalitions${buildParams(limits, { format: 'json' })}`)
}

export function getCoalitionsCsv(caseId, limits) {
  return fetchAuthText(`/api/cases/${encodeURIComponent(caseId)}/coalitions${buildParams(limits, { format: 'csv' })}`)
}

export function getEvidence(caseId, limits) {
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/evidence${buildParams(limits)}`)
}

export function getBestCoalition(caseId, budget, limits) {
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/best-coalition${buildParams(limits, { budget })}`)
}

export function getEvidencePacket(caseId, budget, limits) {
  return fetchAuthJson(`/api/cases/${encodeURIComponent(caseId)}/evidence-packet${buildParams(limits, { budget })}`)
}
