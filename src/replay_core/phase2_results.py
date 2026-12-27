"""
phase2_results.py
-----------------
Member 1 -- the benchmark numbers of the Phase II results chapter in one file: the tests of hypotheses H1 to H4 and the
remaining metrics of the Phase I report's evaluation plan (Table 3.12).

    PowerShell:  $env:PYTHONPATH="src"; python -m replay_core.phase2_results --root data/benchmark --out docs/phase2_results.json

The three systems are scored exactly as `benchmark_run` does (same functions, same seal check). This module adds the
breakdowns by design class and depth, the interaction / redundancy cases, and the three consistency checks. The output is
deterministic: no times, no dates.

The best-coalition check uses varied TEST costs drawn from a fixed seed, because every policy cost is still 1. It shows that
the selection is optimal for given costs; it says nothing about what corrections really cost.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from typing import Any, Sequence

from attribution.coalitions import build_coalition_table
from attribution.optimizer import find_best_coalition
from attribution.shapley import compute_shapley_from_verdict
from policy_engine.benchmark.evaluate import TOL, load_truth, score_case, verify_seal
from policy_engine.corrections import is_exempt
from replay_core.baselines import naive_sequential, naive_split
from replay_core.benchmark_io import load_benchmark_index
from replay_core.benchmark_run import SYSTEMS, aggregate, rate
from replay_core.ledger import analyse
from replay_core.propagation import EDITABLE_FIELDS, propagate_multi
from replay_core.replay import ReplayOperator, subset_key
from replay_core.run_case import CaseRun, run_case

COST_SEED = 2026
BUDGET_SHARES = (Decimal("0.25"), Decimal("0.5"), Decimal("0.75"))


def _pattern(values: dict[str, str | None], players: Sequence[str]) -> str | None:
    """interaction: no event helps alone, all together do. redundancy: any one event alone does the whole job."""
    total, alone = Decimal(values[subset_key(players)] or 0), [Decimal(values[p] or 0) for p in players]
    if len(players) < 2 or not total:
        return None
    if not any(alone):
        return "interaction"
    return "redundancy" if all(a == total for a in alone) else None


def _cascade_net(op: ReplayOperator) -> Decimal:
    """The total after typing every compliant input into the edit panel and pressing Run once."""
    edits = {}
    for n in op.ctx.active_nodes():
        fields = EDITABLE_FIELDS.get(op.ctx.type_of(n), ())
        if fields and not is_exempt(n, op.ctx):
            edits[n] = {f: op.compliant_state.nodes[n][f] for f in fields if f in op.compliant_state.nodes[n]}
    return propagate_multi(op.model, edits).net_after


def _optimality(run: CaseRun, truth: dict) -> list[Decimal]:
    """v(best by brute force over the SEALED values) - v(selected), for three budgets."""
    players = run.verdict.players
    rng = random.Random(f"{COST_SEED}:{run.case_id}")
    costs = {p: Decimal(rng.randint(500, 50000)) for p in players}
    table = build_coalition_table(run.case_id, run.verdict)
    subsets = [(sum(costs[p] for p in s), Decimal(truth["coalition_values"][subset_key(s)]))
               for r in range(len(players) + 1) for s in combinations(players, r)]
    gaps = []
    for share in BUDGET_SHARES:
        budget = sum(costs.values()) * share
        chosen = find_best_coalition(table, budget, costs=costs)
        assert chosen.best_cost <= budget
        gaps.append(max(v for c, v in subsets if c <= budget) - Decimal(truth["coalition_values"][chosen.best_coalition_id]))
    return gaps


def _ledger_mismatch(run: CaseRun, truth: dict) -> bool:
    a, lg = analyse(run.loaded), truth["ledger"]
    pairs = lambda ps: sorted((tuple(sorted(p["pair"])), p["blocked"], tuple(p["authoritative_order"] or ())) for p in ps)
    return (a["resolution_class"], a["blocked"], pairs(a["pairs"])) != (lg["resolution_class"], lg["blocked"], pairs(lg["swappable_pairs"]))


def collect(root: str | Path) -> dict[str, Any]:
    truth = load_truth(root)  # verifies the seal
    rows: dict[str, list[dict]] = {s: [] for s in SYSTEMS}
    confusion: dict[str, Counter] = {s: Counter() for s in SYSTEMS}
    by_class: dict[str, Counter] = {}
    by_hops: dict[int, Counter] = {}
    patterns, gaps, cases = [], [], []
    subsets = mismatched = subset_verdicts_wrong = cascade_wrong = ledger_wrong = 0
    max_v_error = Decimal(0)

    for cid in sorted(load_benchmark_index(root)):
        t, run = truth[cid], run_case(root, cid)
        op, verdict = run.loaded.operator(), run.verdict
        preds = {"replaysemantics": run.prediction, "naive_sequential": naive_sequential(op), "naive_split": naive_split(op)}
        for s, pred in preds.items():
            res = score_case(t, pred)
            res["predicted_classification"] = pred["classification"]
            rows[s].append(res)
            confusion[s][f"{t['classification']} -> {pred['classification']}"] += 1

        ok = rows["replaysemantics"][-1]["classification_correct"]
        for table, key in ((by_class, t["design"]["class"]), (by_hops, t["design"]["hops"])):
            table.setdefault(key, Counter()).update({"cases": 1, "correct": int(ok), t["classification"]: 1})

        # H2: every subset, not only the case total
        for k, sv in verdict.subsets.items():
            subsets += 1
            want, got = t["coalition_values"][k], sv.value
            subset_verdicts_wrong += t["subset_verdicts"][k] != sv.verdict
            if (want is None) != (got is None):
                mismatched += 1
            elif want is not None:
                error = abs(Decimal(want) - got)
                max_v_error = max(max_v_error, error)
                mismatched += error > TOL

        # H3: interaction and redundancy
        if t["shapley"] is not None:
            kind = _pattern(t["coalition_values"], verdict.players)
            if kind:
                sh = compute_shapley_from_verdict(verdict)
                patterns.append({
                    "case_id": cid, "pattern": kind, "seen_by_system": _pattern(run.prediction["coalition_values"], verdict.players),
                    "events": list(verdict.players), "value_alone": [str(verdict.subsets[p].value.quantize(Decimal("0.01"))) for p in verdict.players],
                    "value_together": str(verdict.subsets[subset_key(verdict.players)].value.quantize(Decimal("0.01"))),
                    "shares": {p: str(x) for p, x in run.shapley.items()}, "shares_add_up_exactly": sh.efficiency_holds,
                })
            gaps += _optimality(run, t)

        cascade_wrong += abs(_cascade_net(op) - Decimal(t["compliant_net"])) > TOL
        ledger_wrong += _ledger_mismatch(run, t)
        nets = [sv.nets for sv in verdict.subsets.values() if sv.nets]
        spread = max((max(n) - min(n) for n in nets), default=Decimal(0))  # how far apart the allowed orders end up
        cases.append({"case_id": cid, "verdict": verdict.classification, "class": t["design"]["class"], "hops": t["design"]["hops"],
                      "correctable_events": len(verdict.players), "largest_group": max(map(len, verdict.groups), default=0),
                      "subsets": len(verdict.subsets), "loss": str(Decimal(t["realized_loss"]).quantize(Decimal("0.01"))), "largest_order_difference": f"{spread.normalize():f}"})

    ours = rows["replaysemantics"]
    wrong = lambda s: sum(Decimal(r.get("max_abs_shapley_error", "0")) > TOL for r in rows[s])
    return {
        "benchmark": {k: v for k, v in verify_seal(root).items() if k in ("generator_version", "seed", "num_cases", "hidden_truth_sha256", "quotas")},
        "metrics": {s: aggregate(rows[s]) for s in SYSTEMS},
        "H1": {"confusion": {s: dict(sorted(c.items())) for s, c in confusion.items()},
               "by_class": {k: dict(v) for k, v in sorted(by_class.items())}, "by_hops": {str(k): dict(v) for k, v in sorted(by_hops.items())}},
        "H2": {"subsets_compared": subsets, "subset_values_wrong": mismatched, "subset_verdicts_wrong": subset_verdicts_wrong,
               "largest_value_error": f"{max_v_error:f}"},
        "H3": {"cases": patterns, "completeness_violations": sum(not p["shares_add_up_exactly"] for p in patterns)},
        "H4": {s: {"numbers_issued_for_blocked": sum(r["truth_classification"] == "BLOCKED" and not r["attribution_withheld_correctly"] for r in rows[s]),
                   "share_given_to_a_zero_event": sum(r["truth_classification"] != "BLOCKED" and r["false_attribution"] for r in rows[s]),
                   "valid_cases_with_a_wrong_share": wrong(s), "false_attribution_rate": rate(sum(r["false_attribution"] for r in rows[s]), len(ours))}
               for s in SYSTEMS},
        "consistency": {
            "cascade_mismatches": cascade_wrong, "ledger_mismatches": ledger_wrong, "cases": len(ours),
            "best_coalition": {"selections_checked": len(gaps), "largest_gap": f"{max(gaps):f}", "test_cost_seed": COST_SEED,
                               "budgets": [str(b) for b in BUDGET_SHARES], "costs": "varied test costs, not real remediation costs"}},
        "cases": cases,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The benchmark numbers of the Phase II results chapter.")
    ap.add_argument("--root", default="data/benchmark")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    report = collect(a.root)
    Path(a.out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("cases", "metrics")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
