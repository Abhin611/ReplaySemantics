# Member 3 — Slides Outline (14 Slides)

1. **Title** — ReplaySemantics (Team 20, SCTCE): Shapley Attribution & Tamper-Evident Evidence Layer (Rohit Ajoy, Member 3).
2. **Problem Statement** — Why fair financial loss attribution fails when correction orders interact or policy cannot settle the order.
3. **Architecture & Team Split** — Member 1 (`replay_core`), Member 2 (`policy_engine`), Member 3 (`attribution`, `attribution_routes`, `Attribution.jsx`). Zero rewrites.
4. **Coalition Values from Replay** — How `v(S) = Loss(∅) - Loss(R_P(X, S))` flows from `ConfluenceChecker` (`_checked_case_cached`, never `_ledger_view_cached`).
5. **Exact Shapley Formula** — Formula, axioms (efficiency, symmetry, dummy, additivity), why `Fraction` + `Decimal` (no floats).
6. **Worked Real Example (`RSC-2026-00010`)** — 3 players (`e2, e3, e4`), 8 coalitions, exact fractions (`724926/25`, `569777/25`, `256978/25`) summing to `62,067.24`.
7. **Safety Gate: Refusing `BLOCKED` Cases** — `RSC-2026-00008` (`e2/e3`, `ORDERS_DISAGREE_NO_POLICY_ORDER`): `withheld`, `unavailable` artifact, recursive leak scan proving zero leaked numbers.
8. **Coalition Tables & Exports** — Deterministic `2^n` rows, caching, JSON & RFC-4180 LF CSV export.
9. **Evidence Artifact & Independent Verifier** — Schema `v1.0.0`, `"valid"` vs `"unavailable"`, policy SHA-256 fingerprints, independent Shapley re-derivation from the table alone.
10. **Hash-Chain & Downloadable Evidence Packet** — Canonical JSON, SHA-256 `prev_hash` linking, tamper detection returning `first_bad_index`, consolidated packet.
11. **Cost-Constrained Best Coalition & Path Highlight** — Budget optimization with runner-up & deterministic tie-breaking, indigo dashed halo distinct from swaps/orders, honest placeholder-cost warning.
12. **Evaluation Harness Results (65 Cases)** — Table comparing ReplaySemantics (`1.00` acc / `0.00` FA / `1.00` rej) vs Naive Sequential (`0.25` / `0.17` / `0.00`) and Naive Split (`0.25` / `0.22` / `0.00`, `124,547.55` max error).
13. **Verification & Engineering Discipline** — Full pytest suite (original 290 + Member 3 tests), 146 frontend assertions, Vite production build, cross-`PYTHONHASHSEED` determinism, Firebase auth tests.
14. **Limitations, External Blockers & Next Steps** — Placeholder uniform policy costs (Member 2), no separate oracle version constant (Member 2), VBFA pricing fields unavailable, exponential cost (at most 10 events that affect each other, 16 in all).
