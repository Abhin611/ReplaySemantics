"""Phase 5 tests: Member 3 production evaluation harness."""
from pathlib import Path

import pytest

from attribution.harness import run_evaluation_harness

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def test_harness_on_fixture_benchmark(bench_root):
    r1 = run_evaluation_harness(bench_root)
    r2 = run_evaluation_harness(bench_root)
    assert r1["report_sha256"] == r2["report_sha256"]
    assert r1["shapley_implementation"] == "attribution.shapley.shapley_adapter"
    assert r1["benchmark"]["oracle_version"] is None
    assert r1["benchmark"]["hidden_truth_sha256"] is not None

    m = r1["metrics"]
    rs = m["replaysemantics"]
    assert rs["classification_accuracy"] == 1.0
    assert rs["false_attribution_rate"] == 0.0
    assert rs["invalid_rejection"] == 1.0
    assert rs["valid_acceptance"] == 1.0
    assert rs["efficiency_pass_rate"] == 1.0
    assert m["naive_sequential"]["invalid_rejection"] == 0.0
    assert m["naive_sequential"]["false_attribution_rate"] > 0.0
    assert m["naive_split"]["false_attribution_rate"] > 0.0


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_harness_on_full_60_case_benchmark():
    report = run_evaluation_harness(REAL_BENCH)
    assert report["n_cases"] == 60
    assert report["benchmark"]["generator_version"] == "2.0.0"
    assert report["benchmark"]["hidden_truth_sha256"] == "2b3b5c49c683063bd7669e8b1926c62a7cc680c784d77eaa030632b0de90c071"
    rs = report["metrics"]["replaysemantics"]
    assert rs["classification_accuracy"] == 1.0
    assert rs["false_attribution_rate"] == 0.0
    assert rs["invalid_rejection"] == 1.0
    assert rs["efficiency_pass_rate"] == 1.0
    assert report["metrics"]["naive_sequential"]["false_attribution_rate"] > 0.0
    assert report["metrics"]["naive_split"]["false_attribution_rate"] > 0.0
