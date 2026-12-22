# PR Description — Member 3: Production Shapley Attribution, Evidence Artifacts, Optimization & Hash-Chain

## Summary

Implements all 10 Member 3 deliverables in **new files** with only the minimal allowed additive hooks into existing files. Zero edits were made to `src/replay_core/`, `src/policy_engine/`, `data/benchmark/`, or any pre-existing test file.

- Exact `Fraction` Shapley attribution with `Decimal` money values, efficiency check, marginal breakdown, and strict `BLOCKED`/`None` refusal (`src/attribution/shapley.py`)
- Deterministic coalition tables with caching and JSON/CSV export (`src/attribution/coalitions.py`)
- Canonical JSON evidence artifacts (`"valid"` vs `"unavailable"`) + independent verifier that re-derives Shapley and efficiency from the table alone (`src/attribution/evidence.py`)
- Cost-constrained best coalition solver with runner-up explanation, deterministic tie-breaking, and honest placeholder-cost warning (`src/attribution/optimizer.py`)
- Tamper-evident SHA-256 hash-chain returning `first_bad_index` and never raising on malformed input (`src/attribution/hash_chain.py`)
- Consolidated downloadable evidence packet + independent verifier (`src/attribution/packet.py`)
- 60-case evaluation harness using production Shapley via `shapley_fn=` (`src/attribution/harness.py`)
- Reproducible example generator CLI (`src/attribution/generate_examples.py`)
- 5 new authenticated FastAPI endpoints using `_checked_case_cached` (`src/api/attribution_routes.py`)
- Attribution page wired to real endpoints + Swap Scenario best-coalition highlight overlay

## Existing Files Modified (Exactly 5)

1. `src/api/app.py` — +2 lines (`from api import attribution_routes` and `app.include_router(attribution_routes.router)`). No existing route or shape changed.
2. `frontend/src/pages/Attribution.jsx` — Member 3's page: replaced mock data with live API calls, loading/error/refresh, positive/negative/zero chart bars, `BLOCKED` disagreeing pairs + reason codes, `POLICY_ORDERED` applied rules, budget validation, CSV & packet downloads.
3. `frontend/src/lib/graphLayout.js` — optional 6th argument `bestCoalitionIds = null`; strict no-op when absent/`null`/`undefined`.
4. `frontend/src/pages/Scenario.jsx` — optional toggle & toolbar for best-coalition highlight (disabled on `BLOCKED`, isolated error handling, legend `"selected corrections (not an execution order, not a swap)"`).
5. `frontend/scripts/check-lib.mjs` — appended new assertions only (zero existing assertions altered).

## How to Test (PowerShell)

```powershell
$env:PYTHONPATH="src"
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -m pytest -q
node frontend/scripts/check-lib.mjs
cd frontend; npm.cmd run build; cd ..
```

## Needs Member 1 (Optional / Informational)

- Apply `docs/member3_readme_patch.md` to `README.md` when ready.
- Optional: switch default `shapley_fn` in `src/replay_core/run_case.py` from `provisional_shapley` to `attribution.shapley.shapley_adapter` after team review (currently passed explicitly by `attribution.harness`).
- Informational: `src/api/app.py:931` uses deprecated `@app.on_event("startup")` (FastAPI emits a warning).

## Needs Member 2 (Blockers / Enhancements)

- **Realistic remediation costs (Task 7 blocker):** All 21 entries (`7 corrections × 3 policies`) in `src/policy_engine/policies/P-2026-Q3-001.json`, `P-2026-Q3-002.json`, and `P-2026-Q3-003.json` are currently placeholder `1`s:
  - `price_correction` (×3 policies)
  - `quantity_correction` (×3 policies)
  - `discount_correction` (×3 policies)
  - `tax_correction` (×3 policies)
  - `currency_correction` (×3 policies)
  - `adjustment_correction` (×3 policies)
  - `rounding_correction` (×3 policies)
  - See `docs/examples/member3/ILLUSTRATIVE_remediation_costs.json` (illustrative only — never read by production code). Once updated, `optimizer.py` will automatically stop displaying the placeholder warning.
- **Oracle version constant:** `src/policy_engine/benchmark/reference_sim.py` has no `ORACLE_VERSION` constant. Evidence artifacts and harness reports currently record `manifest.json`'s `generator_version` (`2.0.0`) and `hidden_truth_sha256`.

## Risks & Mitigations

- **Ledger vs full-case verdict mismatch:** Mitigated by using `_checked_case_cached` exclusively on all 5 Member 3 routes (verified against sealed truth in `test_attribution_api.py`).
- **BLOCKED data leakage:** Mitigated by explicit refusal in `shapley.py`, `evidence.py`, `optimizer.py`, `packet.py`, and recursive leak-scanning across all 60 cases in `test_attribution_sweep.py`.
- **Display rounding:** Exact `Fraction` values are preserved; 6-dp display values use `ROUND_HALF_EVEN` (banker's rounding) to match `provisional_shapley` and the sealed truth (`max_abs_shapley_error = 0.000000`).
