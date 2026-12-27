# Member 3 — Viva Notes & Examiner Q&A

Rohit Ajoy (Team 20, ReplaySemantics, SCTCE)

## 1. Plain-Language Summary of Shapley Values

Suppose a set of candidate corrections `N` fixes a financial loss. Because corrections interact (for example, changing a discount changes the tax base), the credit a correction gets can depend on whether you apply it first or last.

The **Shapley value** `φ_i` gives each correction its **fair average extra contribution** across every possible subset `S` it could join:

```text
φ_i = Σ_{S ⊆ N \ {i}} [ |S|! · (n - |S| - 1)! / n! ] · [ v(S ∪ {i}) - v(S) ]
```

- **Efficiency:** `Σ φ_i = v(N) - v(∅)` exactly (no missing or double-counted money).
- **Symmetry:** Two identical corrections always receive identical shares.
- **Dummy player:** An exempt or no-op correction receives exactly `0`.
- **Additivity:** Independent effects add cleanly; negative/harmful effects get negative shares.

## 2. Worked 3-Player Example (Real Benchmark Output: `RSC-2026-00010`)

Case `RSC-2026-00010` is a real **PASS** case with 3 players: `e2`, `e3`, `e4`, and realized loss `62,067.24`.

Real coalition values `v(S)` from `ConfluenceChecker.check_case()`:

| Coalition `S` | `v(S)` |
|---|---:|
| `∅` | `0.00` |
| `{e2}` | `28,997.04` |
| `{e3}` | `22,791.08` |
| `{e4}` | `10,279.12` |
| `{e2, e3}` | `51,788.12` |
| `{e2, e4}` | `39,276.16` |
| `{e3, e4}` | `33,070.20` |
| `{e2, e3, e4}` | `62,067.24` |

Shapley weights for `n = 3`:
- `|S| = 0`: `0! · 2! / 3! = 1/3`
- `|S| = 1`: `1! · 1! / 3! = 1/6`
- `|S| = 2`: `2! · 0! / 3! = 1/3`

Computing `φ_e2`:
- `S = ∅`: `(1/3) × (28,997.04 - 0)` = `9,665.68`
- `S = {e3}`: `(1/6) × (51,788.12 - 22,791.08)` = `4,832.84`
- `S = {e4}`: `(1/6) × (39,276.16 - 10,279.12)` = `4,832.84`
- `S = {e3, e4}`: `(1/3) × (62,067.24 - 33,070.20)` = `9,665.68`
- **Sum:** `φ_e2 = 28,997.04` (exact Fraction: `724926/25`)

Similarly: `φ_e3 = 22,791.08` (`569777/25`), `φ_e4 = 10,279.12` (`256978/25`).
Check efficiency: `28,997.04 + 22,791.08 + 10,279.12 = 62,067.24 = v(N) - v(∅)`.

## 3. Core Concepts in Short

- **How `v(S)` comes from the replay engine:** For subset `S`, `ReplayOperator` applies `S` to the observed case, computes remaining loss, and defines `v(S) = Loss(∅) - Loss(R_P(X, S))`. `ConfluenceChecker` checks all legitimate orders respecting structural locks and uses the policy's authoritative order for `POLICY_ORDERED` subsets.
- **Why exact `Fraction`s instead of floats:** Floats introduce binary rounding drift (e.g. `0.1 + 0.2 != 0.3`), breaking exact efficiency. Dividing `100` among 3 symmetric players is `100/3` exactly in `Fraction`; only the UI display rounds to 6 dp.
- **Why `BLOCKED` cases must be refused:** In `RSC-2026-00008`, `e2` (tax) and `e3` (rounding) disagree by order and policy gives no ordering rule (`ORDERS_DISAGREE_NO_POLICY_ORDER`). Picking an arbitrary order invents fake financial blame. So `attribution_allowed` is `False`, Shapley is `"withheld"`, and every output contains zero numeric shares.
- **Evidence artifact, verifier & hash-chain:** The artifact bundles canonical JSON + SHA-256. `verify_evidence_artifact` independently re-computes Shapley from `coalition_table.rows` alone. `hash_chain.py` links every section (`prev_hash` → `record_hash`) so changing even one character breaks verification and reports `first_bad_index`.

## 4. 28 Examiner Questions & Short Answers

1. **Why Shapley values instead of splitting the loss equally?** Equal split ignores actual impact and interactions (it gave `0.2154` false attribution and `124,547.55` max error on the benchmark). Shapley is the unique fair allocation satisfying efficiency, symmetry, dummy, and additivity.
2. **Why not sequential (one-order) attribution?** Sequential attribution depends arbitrarily on order and ignores `BLOCKED` ambiguity (`0.1692` false attribution rate, `0%` `BLOCKED` rejection).
3. **What are the three verdicts?** `PASS` (all legal orders agree), `POLICY_ORDERED` (orders differ, policy resolves it), `BLOCKED` (orders differ, policy cannot resolve it; attribution withheld).
4. **Why is `POLICY_ORDERED` spelled with an underscore in the API?** It matches `policy_engine.ordering.POLICY_ORDERED` consistently across backend/artifacts; the UI formats it as `POLICY-ORDERED` for display only.
5. **What happens if a single subset is `BLOCKED` while the full set agrees?** The case verdict is the worst subset verdict (`BLOCKED`), so Shapley is still refused because `v(S)` is missing for that subset.
6. **What does the `shapley_adapter` do?** It wraps `compute_shapley` to match `run_case.py`'s `ShapleyFn` signature while raising `AttributionWithheldError` if any `v(S)` is `None`.
7. **Why didn't you modify `run_case.py`?** To respect team ownership boundaries at the time. The production Shapley is now the default in `run_case.py` too, and both scorers share one scoring rule (`replay_core.benchmark_run.aggregate`).
8. **How do you guarantee no floats enter financial math?** `_to_exact_fraction` and optimizer `_to_dec` explicitly raise `TypeError` on `float` and `bool`, and reject `NaN`/`Infinity`.
9. **What is the difference between `values`, `values_display`, and `values_exact`?** `values_exact` is the exact `numerator/denominator`; `values` is full-precision `Decimal` (plain string); `values_display` is rounded to 6 dp (`ROUND_HALF_EVEN`) for display, matching `provisional_shapley` and the sealed truth.
10. **What is `max_abs_shapley_error` on the 65-case benchmark?** `0.000000`: exact `Fraction` values agree, and 6-dp display rounding uses `ROUND_HALF_EVEN` to match `provisional_shapley` and the sealed truth exactly.
11. **How do you handle negative contributions?** Allowed! If a correction worsens `v(S)`, its marginal contribution is negative, the UI bar renders in red below zero, and the optimizer excludes it if omitting it gives higher gain.
12. **What happens to exempt (approved exception) events?** They stay as players with `0` effect in every coalition, so their Shapley value is strictly `0`.
13. **What is the time complexity of exact Shapley?** `O(n · 2^n)` subsets. That is why `MAX_PLAYERS = 16` (`2^16 = 65,536` coalitions) is enforced with a clear HTTP `422` error.
14. **Why not approximate Shapley with Monte Carlo sampling?** For `n ≤ 10`, exact computation is fast (milliseconds) and gives zero variance, exact efficiency, and full audit reproducibility.
15. **Why must API routes use `_checked_case_cached` instead of `_ledger_view_cached`?** `_ledger_view_cached` only evaluates posted-amount nodes for display swaps. `_checked_case_cached` evaluates all active nodes and matches the full-case pipeline and sealed truth.
16. **How is authentication enforced on your new endpoints?** `attribution_routes.py` is mounted on `app` which has `dependencies=[Depends(scope_request)]`, enforcing Firebase ID tokens (401/403) and active-log scoping (409) automatically.
17. **What happens on a real SAP VBFA log?** It has no pricing fields (`unit_price`, `discount`, `tax`, `fx`). Routes return HTTP `422` and the UI displays `"not applicable"` rather than a misleading zero or `PASS`.
18. **How is a cost-constrained best coalition different from a swap scenario?** Best coalition answers *which* corrections to fund under a budget. A swap scenario asks *what happens if two posted documents ran in a different order* using recorded inputs.
19. **Why does the best-coalition card show "placeholder uniform costs"?** All 3 policy JSON files currently set `remediation_cost: 1` for all 7 corrections (a Member 2 blocker). We never edit Member 2's policy files and flag the placeholder honestly.
20. **How are ties broken in the optimizer?** Deterministically: highest `improvement_vs_empty`, then lowest `total_cost`, then smallest coalition size, then lexicographically smallest sorted member tuple.
21. **What does the independent evidence verifier check?** Required schema keys, `evidence_sha256` digest, `status` discriminator, `BLOCKED` leak scan, AND full re-computation of Shapley and efficiency directly from `coalition_table.rows` (without calling `compute_shapley`).
22. **What does the hash-chain protect against?** Any modification to a payload, hash, `prev_hash` link, record order, deletion, insertion, or truncation. `verify_chain` returns `first_bad_index` and never raises on malformed input.
23. **Does a hash-chain make the data unmodifiable by an admin?** No — it provides *tamper evidence*, not tamper prevention. If someone edits a record without recomputing and anchoring the head hash elsewhere, verification immediately catches it.
24. **How do you prove determinism across runs?** Canonical JSON (`sort_keys=True`, compact separators, UTF-8) with no timestamps/UUIDs/paths inside hashed payloads. Tested across `PYTHONHASHSEED = 0, 42, 12345` via subprocess.
25. **What does the benchmark oracle prove — and NOT prove?** It proves exact agreement between two independent team implementations on the frozen synthetic domain. It does NOT prove real-world ERP financial truth.
26. **Why are there 65 benchmark cases instead of 54?** The 54-case matrix covers resolution class × hops × policy; 6 larger cases (`RSC-2026-00055` to `00060`) add graphs of up to 15 candidate events (2 per verdict), and 5 split cases (`RSC-2026-00061` to `00065`) have 11 to 16 correctable events.
27. **What happens if someone opens an evidence JSON from a `BLOCKED` case?** It has `evidence_status: "unavailable"`, `values: null`, `marginals: null`, `efficiency: null`, `full_coalition_value: null`, plus reason codes and disagreeing pairs.
28. **How is the code tested against regressions?** `pytest` runs all 290 original team tests plus Member 3's unit, hardening, API, and 65-case sweep tests, and `node frontend/scripts/check-lib.mjs` verifies all 158 frontend logic assertions.
