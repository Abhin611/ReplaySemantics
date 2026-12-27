# Frozen results (28 December 2026)

These are the numbers to use in the report, slides and demo. The version they belong to is the commit that added this file. If the
benchmark, policies or engine change, run the commands below again and update this file.

| Item | Value |
|---|---|
| Benchmark | 65 cases, generator 2.1.0, seed 7 |
| Seal (SHA-256 of the hidden answers) | `6fe8f4d3b0ca005e082f86357e567995f719ad661cea524601de71fa6e7c470e` |
| Policies | P-2026-Q3-001, -002, -003 |
| Tests | 532 Python (2 of them need Postgres and are skipped without it), 158 frontend assertions |

| Metric | ReplaySemantics | Naive sequential | Naive split |
|---|---|---|---|
| Classification accuracy | 1.0000 | 0.2462 | 0.2462 |
| Valid cases with correct verdict and correct numbers | 1.0000 | 0.2963 | 0.2037 |
| BLOCKED cases refused | 1.0000 | 0.0000 | 0.0000 |
| False-attribution rate | 0.0000 | 0.1692 | 0.2154 |
| Largest error in a share | 0.000000 | 0.000000 | 124,547.55 |

Most other figures in the results chapter are in [phase2_results.json](phase2_results.json). The rest come from:

- shares adding up in all 54 valid cases: [attribution_evaluation_report.json](attribution_evaluation_report.json)
- 60 smaller and 250 random cases, split against full search: `tests/test_confluence_groups.py`
- times: `run_case` measured on one laptop, so they will differ on another
- SAP facts: `extract_candidate_events` on event `e977` with the default 3 hops (20 events, 190 free pairs)

## How it was checked

- A fresh copy of the project was downloaded into an empty folder and installed from `requirements.txt` and `package.json`.
- There, all tests passed, the benchmark was generated again and came out identical, the scores matched the saved ones, and the
  website was built.
- All 14 pages were opened in a browser. This found three problems, which are fixed in this version: the Replay Graph used too short a
  look-back and showed PASS for 13 deeper cases, a Dashboard row always opened the first case, and the Attribution page repeated
  the same calculation. None of them affected the scores. All tests were run again after the fixes.

## Not frozen

| Item | Why | Who |
|---|---|---|
| Best coalition by real cost | Every correction still costs 1 in the policy files | Ashwathy |
| Differences below one cent | No minimum difference is applied. A rule could change up to 3 cases: 00008, 00016 and 00026 | Ashwathy and Rohit |
| Audit log on Postgres | Tested on SQLite only. Check it before hosting | Abhin |

## Repeat it

```powershell
$env:PYTHONPATH="src"
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m replay_core.benchmark_run --root data/benchmark --out docs/benchmark_results.json
.venv\Scripts\python -m replay_core.phase2_results --root data/benchmark --out docs/phase2_results.json
```
