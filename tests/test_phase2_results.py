"""The saved numbers of the results chapter belong to the benchmark and the scores that are in the repository."""
import json
from decimal import Decimal
from pathlib import Path

from policy_engine.benchmark.evaluate import verify_seal
from replay_core.phase2_results import _pattern

ROOT = Path(__file__).resolve().parents[1]
SAVED = json.loads((ROOT / "docs" / "phase2_results.json").read_text(encoding="utf-8"))


def test_the_saved_results_belong_to_this_benchmark_and_match_the_scorer():
    manifest = verify_seal(ROOT / "data" / "benchmark")
    assert SAVED["benchmark"]["hidden_truth_sha256"] == manifest["hidden_truth_sha256"]
    scored = json.loads((ROOT / "docs" / "benchmark_results.json").read_text(encoding="utf-8"))
    assert SAVED["metrics"] == scored["metrics"]


def test_the_breakdowns_add_up():
    n = SAVED["benchmark"]["num_cases"]
    for table in ("by_class", "by_hops"):
        assert sum(row["cases"] for row in SAVED["H1"][table].values()) == n
    for confusion in SAVED["H1"]["confusion"].values():
        assert sum(confusion.values()) == n
    assert SAVED["H2"]["subsets_compared"] == sum(c["subsets"] for c in SAVED["cases"])
    for c in SAVED["cases"]:  # orders disagree exactly in the cases that are not PASS
        assert (Decimal(c["largest_order_difference"]) > 0) == (c["verdict"] != "PASS"), c["case_id"]


def test_interaction_and_redundancy_are_told_apart():
    assert _pattern({"": "0", "a": "0", "b": "0", "a,b": "5"}, ("a", "b")) == "interaction"
    assert _pattern({"": "0", "a": "5", "b": "5", "a,b": "5"}, ("a", "b")) == "redundancy"
    assert _pattern({"": "0", "a": "2", "b": "3", "a,b": "5"}, ("a", "b")) is None
