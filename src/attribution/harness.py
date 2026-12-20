"""
harness.py
----------
Member 3 -- Production evaluation harness aligned with replay_core.benchmark_run.

Runs all benchmark cases through:
  * replaysemantics   (run_case with production shapley_adapter)
  * naive_sequential  (baselines.naive_sequential with production shapley_adapter)
  * naive_split       (baselines.naive_split)

Scores every prediction against the sealed truth ONLY via policy_engine.benchmark.evaluate
(load_truth verifies the SHA-256 seal). Never opens hidden/truth.json directly and never
uses provisional_shapley.

Records benchmark generator_version, hidden_truth_sha256, and explicitly notes that
reference_sim.py has no separate oracle_version constant.

CLI:
    PowerShell:  $env:PYTHONPATH="src"; python -m attribution.harness --root data/benchmark
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

from attribution.evidence import load_benchmark_manifest, sha256_canonical
from attribution.shapley import compute_shapley_from_verdict, shapley_adapter
from policy_engine.benchmark.evaluate import TOL, load_truth, score_case
from replay_core.baselines import naive_sequential, naive_split
from replay_core.benchmark_io import load_benchmark_index
from replay_core.run_case import run_case

SYSTEMS = ("replaysemantics", "naive_sequential", "naive_split")
HARNESS_VERSION = "1.0.0"


def _rate(num: int, den: int) -> float | None:
    return None if den == 0 else round(num / den, 4)


def _wrong_number(res: dict[str, Any]) -> bool:
    return Decimal(res.get("max_abs_shapley_error", "0")) > TOL


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    valid = [r for r in rows if r["truth_classification"] != "BLOCKED"]
    invalid = [r for r in rows if r["truth_classification"] == "BLOCKED"]
    coal_ok = lambda r: Decimal(r.get("max_abs_coalition_error", "0")) <= TOL
    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_family[r["family"]].append(r)

    eff_checked = [r for r in rows if r.get("efficiency_holds") is not None]
    return {
        "cases": len(rows),
        "classification_accuracy": _rate(sum(1 for r in rows if r["classification_correct"]), len(rows)),
        "valid_cases": len(valid),
        "invalid_cases": len(invalid),
        "valid_acceptance": _rate(
            sum(
                1
                for r in valid
                if r["predicted_classification"] != "BLOCKED"
                and r["classification_correct"]
                and not _wrong_number(r)
                and coal_ok(r)
                and not r["false_attribution"]
            ),
            len(valid),
        ),
        "invalid_rejection": _rate(
            sum(1 for r in invalid if r["predicted_classification"] == "BLOCKED" and r["attribution_withheld_correctly"]),
            len(invalid),
        ),
        "false_attribution_rate": _rate(sum(1 for r in rows if r["false_attribution"]), len(rows)),
        "false_attribution_on_blocked": _rate(sum(1 for r in invalid if r["false_attribution"]), len(invalid)),
        "false_attribution_on_valid": _rate(sum(1 for r in valid if r["false_attribution"]), len(valid)),
        "efficiency_pass_rate": _rate(sum(1 for r in eff_checked if r["efficiency_holds"]), len(eff_checked)),
        "max_abs_shapley_error": str(
            max((Decimal(r["max_abs_shapley_error"]) for r in rows if "max_abs_shapley_error" in r), default=Decimal(0))
        ),
        "max_abs_coalition_error": str(
            max(
                (Decimal(r["max_abs_coalition_error"]) for r in rows if "max_abs_coalition_error" in r),
                default=Decimal(0),
            )
        ),
        "by_family": {
            f: {
                "n": len(rs),
                "classification_correct": sum(1 for r in rs if r["classification_correct"]),
                "false_attribution": sum(1 for r in rs if r["false_attribution"]),
            }
            for f, rs in sorted(by_family.items())
        },
    }


def run_evaluation_harness(root: str | Path) -> dict[str, Any]:
    """Run all benchmark cases with production Shapley and score against sealed truth."""
    truth = load_truth(root)  # verifies seal
    manifest_info = load_benchmark_manifest(root)
    ids = sorted(load_benchmark_index(root))
    rows: dict[str, list[dict[str, Any]]] = {s: [] for s in SYSTEMS}

    for cid in ids:
        t = truth[cid]
        # Production Shapley passed explicitly via shapley_fn (run_case.py untouched)
        run = run_case(root, cid, shapley_fn=shapley_adapter)
        prod_shap = compute_shapley_from_verdict(run.verdict)
        op = run.loaded.operator()
        preds = {
            "replaysemantics": run.prediction,
            "naive_sequential": naive_sequential(op, shapley_fn=shapley_adapter),
            "naive_split": naive_split(op),
        }
        for system, pred in preds.items():
            res = score_case(t, pred)
            res["system"] = system
            res["predicted_classification"] = pred["classification"]
            if system == "replaysemantics":
                res["shapley_status"] = prod_shap.status
                res["efficiency_holds"] = prod_shap.efficiency_holds if prod_shap.is_valid else None
            else:
                res["shapley_status"] = "issued"
                res["efficiency_holds"] = None
            rows[system].append(res)

    report: dict[str, Any] = {
        "harness_version": HARNESS_VERSION,
        "shapley_implementation": "attribution.shapley.shapley_adapter",
        "benchmark": manifest_info,
        "n_cases": len(ids),
        "tolerance": str(TOL),
        "metrics": {s: _aggregate(rows[s]) for s in SYSTEMS},
        "rows": rows,
    }
    report["report_sha256"] = sha256_canonical(report)
    return report


def _print_report(report: dict[str, Any]) -> None:
    bm = report["benchmark"]
    print(
        f"ReplaySemantics Member 3 Evaluation Harness v{report['harness_version']} "
        f"({report['n_cases']} cases, generator={bm.get('generator_version')}, "
        f"oracle_version={bm.get('oracle_version')})"
    )
    print(f"Shapley implementation: {report['shapley_implementation']}")
    print(f"Truth SHA-256: {bm.get('hidden_truth_sha256')}\n")
    cols = [
        "classification_accuracy",
        "valid_acceptance",
        "invalid_rejection",
        "false_attribution_rate",
        "false_attribution_on_blocked",
        "false_attribution_on_valid",
        "efficiency_pass_rate",
        "max_abs_shapley_error",
        "max_abs_coalition_error",
    ]
    print(f"{'metric':32}" + "".join(f"{s:>20}" for s in SYSTEMS))
    for c in cols:
        print(f"{c:32}" + "".join(f"{str(report['metrics'][s][c]):>20}" for s in SYSTEMS))


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Member 3 evaluation harness using production Shapley.")
    ap.add_argument("--root", default="data/benchmark")
    ap.add_argument("--out", help="optional path to write deterministic JSON report")
    args = ap.parse_args(argv)
    report = run_evaluation_harness(args.root)
    _print_report(report)
    if args.out:
        out_path = Path(args.out)
        out_path.write_text(json.dumps(report, sort_keys=True, indent=2), encoding="utf-8")
        print(f"\nreport -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
