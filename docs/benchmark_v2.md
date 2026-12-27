# Benchmark v2 and the Replay Analysis view

## 1. The idea in one paragraph
In the frozen money domain a loss can only come from two places. A wrong **input** (unit price, quantity, FX rate, a manual
adjustment) is fixed by *editing* it, after which one cascade recomputes every dependent. A stale **posted amount** (the stored
result on a discount, tax or rounding document) is fixed by *re-deriving* it, and when two such documents interact the **order**
of re-deriving changes the total. The corrected ledger C is the observed case with every non-exempt input restored and every
posted amount left as posted. Everything in the new view is read off C.

## 2. Resolution classes (computed by the system AND by the independent oracle)
Let P = active, non-exempt discount / tax / rounding nodes. A pair (a, b) in P is **swappable** when the log does not lock it
(locks are transitively closed over *all* reachable events, then restricted) and re-deriving a-then-b vs b-then-a from C gives
different totals. It is **authoritative** when the policy orders it (rule ids reported), otherwise **BLOCKED**.

| class | condition |
|---|---|
| SWAP_ONLY | swappable pair exists, no wrong input |
| BOTH | swappable pair exists and at least one wrong input |
| MULTI_EDIT_ONLY | no swappable pair, wrong input(s) (or locked posted nodes) |
| DIRECT_FIX | no swappable pair, no wrong input, a stale posted node |

`blocked` is a flag on a case: some swappable pair (or subset) the policy cannot order. Loss split: `loss_from_stale_amounts`
= Loss(C) (what only re-deriving posted amounts removes); `loss_from_inputs` = Loss(observed) - Loss(C).

## 3. The 54-case matrix, and the 6 larger cases
| | 1 hop | 2 | 3 | 4 | 5 | total |
|---|---|---|---|---|---|---|
| Direct fix | 4 | | | | | 4 |
| Swap only | | 4 | 3 | 2 | 1 | 10 |
| Multi-edit only | | 5 | 6 | 2 | 1 | 14 |
| Both | | 11 | 12 | 2 | 1 | 26 |
| **total** | 4 | 20 | 21 | 6 | 3 | 54 |

BLOCKED: 3 swap-only + 6 both = 9 (policy -002: 5 cases, partly resolved; policy -003: 4 cases, nothing resolves).
Policies: -001 45 cases, -002 5, -003 4. Multi-edit cases keep the attribution demos (single, independent, interaction,
redundancy, exception) and add locked posted-node chains with a deep price.

Six larger cases follow the matrix (`LARGE_SPECS`), two per case-level verdict. Their ids come last, so cases 1-54 are unchanged.

| case | verdict | candidate events | correctable | deepest correctable hop | policy |
|---|---|---|---|---|---|
| RSC-2026-00055 | PASS | 12 | 4 adjustments (interaction) | 4 | -001 |
| RSC-2026-00056 | PASS | 15 | 5 adjustments (independent) | 3 | -001 |
| RSC-2026-00057 | POLICY-ORDERED | 13 | discount, tax, rounding | 3 | -001 |
| RSC-2026-00058 | POLICY-ORDERED | 15 | 2 discounts, tax, rounding, price, currency | 4 | -001 |
| RSC-2026-00059 | BLOCKED | 14 | discount, tax, rounding | 3 | -003 |
| RSC-2026-00060 | BLOCKED | 15 | discount, tax, rounding, quantity, currency | 4 | -002 |

The rest of each case is context events. The money model allows one tax, rounding, price, quantity and currency event, and
the oracle tries every order of at most 7 correctable events (the checker searches up to 10 directly), so 15 events cannot all move money. Context events
still make the traversal, the graph and the order constraints larger.
Depth comes from chains of context events (they move no money), so the graph grows deep, not wide. A "hop" is one step through a
linked document; the deepest *correctable* event defines a case's depth. `generate_matrix_benchmark` fails loudly if any quota is missed.

### Five split cases (RSC-2026-00061 to 00065)

More than 10 correctable events, so the checker has to split them into independent groups. All are policy-ordered under -001.

| case | candidate events | correctable | affect each other | stand alone | deepest hop |
|---|---|---|---|---|---|
| RSC-2026-00061 | 17 | 11 | 5 | 6 adjustments | 3 |
| RSC-2026-00062 | 19 | 12 | 6 | 6 adjustments | 4 |
| RSC-2026-00063 | 20 | 13 | 6 | 7 adjustments | 3 |
| RSC-2026-00064 | 22 | 14 | 6 | 8 adjustments | 4 |
| RSC-2026-00065 | 25 | 16 | 7 | 9 adjustments | 4 |

The oracle cannot try all 16! orders. It still tries every order of the events that affect each other (at most 7) and adds the
adjustments as plain amounts, after checking the conditions that make this exact (whole cents, a positive total, half-up rounding);
a draft that breaks one is drawn again. It does not use the checker's own grouping, and it equals the every-order oracle on every
small case it accepts (`tests/test_split_benchmark.py`).

All 65 cases together:

| | |
|---|---|
| Verdict | PASS 16, POLICY-ORDERED 38, BLOCKED 11 |
| Class | Direct fix 4, swap only 12, multi-edit only 16, both 33 |
| Depth | 1 hop 4, 2 hops 20, 3 hops 26, 4 hops 12, 5 hops 3 |
| Policy | -001 54 cases, -002 6, -003 5 |
| Score | ReplaySemantics 1.00 accuracy / 0.00 false attribution; naive sequential 0.25 / 0.17; naive split 0.25 / 0.22 |

## 4. Limits (all cases)
`min_events` (warn only), `max_events` (none by default), `max_hops`. A case's public `suggested_max_hops` (read off the public
log) is the depth its correctable events need. The scorers use it, and so does the website when no `max_hops` is given, so all 65
cases are complete by default (15 of them need 4 or 5 hops). Real SAP logs use 3. Choosing a smaller depth marks the result
**partial** and says what to raise. Completeness uses only public data: no correctable event may be
dropped or lie beyond `max_hops`, and the kept events must explain the case's stated realised loss.

## 5. Swaps on the pages
This benchmark's verdicts and truth come from **corrections** (restore the input, re-derive the amount). The Replay Console, Replay
Analysis and Swap Scenario pages *display* **swaps** (`replay_core/swap.py`): chosen posted documents run in another order with their
recorded inputs, so the posted order reproduces the original graph and a value moves only when the order requires it. Swappable pairs
are still detected by corrections. A swap that runs tax before a discount uses `domain.discount_after_tax`, the one extension to the
frozen domain; the pipeline, the compliant net and every correction are unchanged.

## 6. Limitations
* The oracle (`reference_sim.py`) is written by the same team, so 100% means agreement with that model, not real-world truth.
* The domain is small (7 correction types) and the arithmetic basic by design; a tiered discount / cap would be the next rule.
* Discounts are rate-based. A fixed-amount discount is not modelled, and is recorded as future scope.
* The exact checker is exponential in correctable events. Up to 10 are searched directly; 11 to 16 are answered when they split into
  groups of at most 10 that cannot affect each other, and refused otherwise (never estimated). Real SAP events (20 candidates) have no
  pricing fields and stop at stages 1-2b.
* "Swappable" is defined on the pair alone, starting from C; a pair that only disagrees in the presence of a third node is
  still caught by the subset summary, not by the pair list.
* Multi-hop depth is built with context events, which makes deep graphs possible but synthetic.
* Orders are compared exactly: a difference below one cent still counts as a disagreement. RSC-2026-00008 is BLOCKED by 0.00225.
  A tolerance would unblock it and contradict the sealed truth, so none is applied. (The scorer's 0.001 tolerance only compares
  the system's numbers with the truth; it never decides a verdict.)
* Shapley (`attribution.shapley`, exact) is intentionally outside the new view.
