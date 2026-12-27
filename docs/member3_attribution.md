# Member 3 — Shapley Attribution, Evidence Artifacts & Integrity Layer

Owner: **Rohit Ajoy (Member 3, Team 20, SCTCE)**

## 1. Architecture & Data Flow

```text
OCEL 2.0 Log (public benchmark)
   │
   ▼  (Member 1: replay_core)
LoadedCase ──► ConfluenceChecker.check_case() ──► CaseVerdict (full active nodes)
                                                     │
        ┌────────────────────────────────────────────┴───────────────┐
        ▼                                                            ▼
src/attribution/coalitions.py                           src/attribution/shapley.py
  CoalitionTable (2^n rows, JSON/CSV, cache)              ShapleyResult (exact Fraction,
        │                                                 Decimal display, marginals,
        │                                                 efficiency check, BLOCKED refusal)
        ├──────────────────┬─────────────────────────────────────────┤
        ▼                  ▼                                         ▼
src/attribution/     src/attribution/                          src/attribution/
  optimizer.py         evidence.py                               harness.py
  BestCoalitionResult  Canonical JSON artifact                   65-case benchmark evaluation
  (budget-feasible,    ("valid" | "unavailable")                 vs naive_sequential & naive_split
   tie-break, warning) + verify_evidence_artifact()
        │                  │
        └────────┬─────────┘
                 ▼
        src/attribution/packet.py  +  src/attribution/hash_chain.py
          Consolidated downloadable evidence packet + SHA-256 chain
          + verify_evidence_packet() + verify_chain()
                 │
                 ▼
        src/api/attribution_routes.py  (mounted via 2-line hook in src/api/app.py)
          Firebase Auth + active-log scoping + full-case _checked_case_cached
                 │
                 ▼
        frontend/src/pages/Attribution.jsx  &  Scenario.jsx (optional highlight)
          attributionApi.js · attributionHelpers.js · CoalitionTable · EvidenceViewer · BestCoalitionCard
```

**Critical design rule:** All Member 3 API routes call `app._checked_case_cached` (the **full active-node** `CaseVerdict`), **never** `_ledger_view_cached` (which only checks posted-amount nodes for interactive swaps). That guarantees API coalition values, Shapley shares, and evidence artifacts match the full-case replay pipeline and sealed truth.

## 2. Module Reference (`src/attribution/`)

| Module | Purpose | Key Public Functions / Classes |
|---|---|---|
| `shapley.py` | Exact Shapley values & `BLOCKED` refusal | `compute_shapley`, `compute_shapley_from_verdict`, `shapley_adapter`, `ShapleyResult`, `MarginalContribution` |
| `coalitions.py` | Deterministic coalition table, cache, JSON/CSV export | `build_coalition_table`, `CoalitionTableCache`, `export_coalitions_json`, `export_coalitions_csv` |
| `evidence.py` | Canonical JSON evidence artifact & independent verifier | `build_evidence_artifact`, `verify_evidence_artifact`, `verify_evidence_digest`, `canonical_json`, `sha256_canonical` |
| `optimizer.py` | Cost-constrained best coalition solver | `find_best_coalition`, `resolve_player_costs`, `BestCoalitionResult` |
| `hash_chain.py` | Tamper-evident SHA-256 link chain | `HashChain`, `build_chain`, `verify_chain`, `ChainVerificationResult` |
| `packet.py` | Consolidated downloadable packet & independent verifier | `build_evidence_packet`, `verify_evidence_packet`, `export_packet_json` |
| `harness.py` | 65-case evaluation harness using production Shapley | `run_evaluation_harness`, `main` |
| `generate_examples.py` | Reproducible CLI creating `docs/examples/member3/` | `generate_examples`, `main` |

## 3. API Reference (`src/api/attribution_routes.py`)

All endpoints require `Authorization: Bearer <Firebase ID token>` (401/403) and an open event log (409). Non-benchmark logs (e.g. VBFA) return HTTP `422`. Query bounds: `max_events ∈ [1, 500]`, `min_events ∈ [0, 500]`, `max_hops ∈ [1, 20]`.

| Endpoint | Response | Notes |
|---|---|---|
| `GET /api/cases/{case_id}/attribution` | JSON | Verdict, `applied_rules`, `blocked_details`, financial summary, player metadata, exact Shapley + marginals, coalition summary |
| `GET /api/cases/{case_id}/coalitions?format=json\|csv` | JSON or `text/csv` | Deterministic `2^n` rows; CSV includes `Content-Disposition: attachment` |
| `GET /api/cases/{case_id}/evidence` | JSON | Canonical artifact (`status`/`evidence_status`: `"valid"` or `"unavailable"`) + `evidence_sha256` |
| `GET /api/cases/{case_id}/best-coalition?budget=3` | JSON | Optimal feasible coalition, `runner_up`, `using_placeholder_uniform_costs` warning; 422 on negative/NaN/inf/non-numeric budget |
| `GET /api/cases/{case_id}/evidence-packet?budget=` | JSON attachment | Consolidated packet with `hash_chain` and `packet_sha256` |

Existing routes in `src/api/app.py` are **completely unchanged** (only a 2-line `include_router` hook was added at the bottom of `app.py`).

## 4. Evidence Artifact Schema (`v1.0.0`)

Top-level required keys: `schema_version`, `status`, `evidence_status`, `source`, `case_id`, `target_event_id`, `benchmark`, `verdict`, `attribution_eligibility`, `policy_resolution`, `candidate_events`, `coalition_table`, `attribution`, `financial_result`, `calculation_metadata`, `validation`, `evidence_sha256`.

- **`"valid"` form (`PASS` / `POLICY_ORDERED`):** contains exact `values_exact` (`numerator`/`denominator`/`ratio`/`decimal_is_exact`), `values`, `values_display` (6 dp), `efficiency` (`holds: true`), per-player `marginals`, authoritative `full_coalition_value` and `full_coalition_order`.
- **`"unavailable"` form (`BLOCKED` / withheld):** forces `values`, `values_display`, `values_exact`, `marginals`, `efficiency`, `empty_coalition_value`, `grand_coalition_value`, and `full_coalition_value` to `null`. Lists `blocked_reason_codes`, `disagreeing_pairs`, and `unresolved_pairs`.

## 5. Precision, Determinism & `BLOCKED` Guarantees

- **Arithmetic:** All Shapley weights, marginal sums, and efficiency checks use Python `fractions.Fraction`. All monetary values use `decimal.Decimal` (floats, booleans, `NaN`, and `Infinity` are rejected).
- **Formatting:** Decimals serialize as plain strings without exponent notation (`1E-6` → `"0.000001"`, `1E+12` → `"1000000000000"`). Six-decimal display rounding uses `ROUND_HALF_EVEN` (Python's default) to match `provisional_shapley` and the sealed truth; exact `Fraction` values remain unrounded.
- **Verdict strings:** Always `POLICY_ORDERED` (underscore) in API/artifacts; UI displays `POLICY-ORDERED` (hyphen).
- **Determinism:** Sorted keys (`sort_keys=True`), compact canonical JSON (`separators=(",", ":")`, `ensure_ascii=False`), sorted players, subsets sorted by `(size, members)`, LF CSV line endings, no timestamps/UUIDs/paths inside hashed payloads. Verified identical across `PYTHONHASHSEED=0, 42, 12345`.
- **Player cap:** `MAX_PLAYERS = 16` (matching `ConfluenceChecker.MAX_TOTAL_PLAYERS`; above 10 events the checker needs independent groups, and the per-step `marginals` are left out of the JSON, and evidence rows keep only coalition, verdict and value). Exceeding it returns a clear error / HTTP `422` — never silent truncation.

## 6. Known Limitations & External Dependencies

1. **Placeholder remediation costs (Needs Member 2):** All 3 policy files (`P-2026-Q3-001/002/003.json`) set `remediation_cost: 1` for all 7 corrections (21 entries). The optimizer labels every policy-derived result as `"using placeholder uniform costs"`.
2. **No separate oracle version constant (Needs Member 2):** `reference_sim.py` has no version string; evidence artifacts and harness reports record `manifest.json`'s `generator_version` (`2.0.0`) and `hidden_truth_sha256`.
3. **Real logs (VBFA / uploaded OCEL 2.0):** Have no pricing fields, so stages 3–5 and attribution return HTTP `422` and show `"not applicable"` in the UI.
4. **Exponential exact computation:** Exact Shapley evaluates `2^n` subsets, capped at `n = 10`.

## 7. How to Run (PowerShell)

```powershell
# Python tests (using existing venv read-only)
$env:PYTHONPATH="src"
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -m pytest -q

# Frontend logic assertions & production build
node frontend/scripts/check-lib.mjs
cd frontend; npm.cmd run build; cd ..

# Evaluation harness & example artifacts
$env:PYTHONPATH="src"
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -m attribution.harness --root data/benchmark --out docs/attribution_evaluation_report.json
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -m attribution.generate_examples --root data/benchmark --out docs/examples/member3 --budget 2
```
