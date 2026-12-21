# Proposed README Patch for Abhin (Member 1)

> **Do NOT apply automatically.** Hand this snippet to Abhin so Member 1 can merge Member 3's status updates into `README.md`.

## 1. Team table row update

```markdown
| Rohit Ajoy (Member 3) | Shapley attribution, evidence artifact, hash-chain | `src/attribution/`, `src/api/attribution_routes.py`, `frontend/src/pages/Attribution.jsx` |
```

## 2. Project status — move these from "Not finished" to "Working"

- Production exact Shapley attribution (`Fraction` weights, `Decimal` money, `BLOCKED` refusal)
- Coalition-table generation, caching, and JSON/CSV export
- Canonical evidence artifact & independent verifier (`valid` vs `unavailable`)
- Tamper-evident SHA-256 hash-chain & consolidated downloadable evidence packet
- Cost-constrained best coalition optimizer (flagged as using placeholder uniform costs until policy costs are updated)
- Attribution page wired to real backend API endpoints (`GET /api/cases/{id}/attribution`, `/coalitions`, `/evidence`, `/best-coalition`, `/evidence-packet`)
- Best-coalition path highlighting overlay on Swap Scenario (distinct from execution order and swaps)
- Member 3 evaluation harness (`python -m attribution.harness`)

## 3. Page table row update

```markdown
| Attribution | `/attribution` | Exact Shapley values, coalition table, best coalition, evidence artifact & packet download | Real (synthetic benchmark cases) |
```

## 4. API table additions

```markdown
| `GET /api/cases/{id}/attribution` | Exact Shapley values, marginals, eligibility and `BLOCKED` details (full-case verdict) |
| `GET /api/cases/{id}/coalitions?format=json\|csv` | Deterministic `2^n` coalition table export |
| `GET /api/cases/{id}/evidence` | Canonical evidence artifact (`valid` or `unavailable`) + SHA-256 digest |
| `GET /api/cases/{id}/best-coalition?budget=` | Budget-feasible best coalition (notes placeholder uniform costs while all policy costs = 1) |
| `GET /api/cases/{id}/evidence-packet?budget=` | Consolidated downloadable hash-chained evidence packet |
```

## 5. Test count update

Update the test counts line to reflect the actual totals from the final verification command (reported in the PR description / final report).
