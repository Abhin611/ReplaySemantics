"""Tests verifying 6-dp display rounding uses ROUND_HALF_EVEN to match provisional_shapley and sealed truth."""
from __future__ import annotations

import copy
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from attribution.coalitions import build_coalition_table
from attribution.evidence import build_evidence_artifact, sha256_canonical, verify_evidence_artifact
from attribution.shapley import compute_shapley, compute_shapley_from_verdict
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import CaseVerdict, ConfluenceChecker, SubsetVerdict
from replay_core.run_case import provisional_shapley

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def test_half_even_rounding_in_shapley_and_coalition_table():
    # 0.0000125 -> 0.000012 (even), 0.0000135 -> 0.000014 (even)
    v_even_low = Decimal("0.0000125")
    v_even_high = Decimal("0.0000135")
    v_both = v_even_low + v_even_high

    coalition_vals = {
        "": Decimal("0"),
        "a": v_even_low,
        "b": v_even_high,
        "a,b": v_both,
    }
    res = compute_shapley(["a", "b"], coalition_vals, classification="PASS")
    assert res.is_valid
    # Exact Fractions must remain completely unrounded
    assert res.values_exact["a"] == Fraction(125, 10**7)
    assert res.values_exact["b"] == Fraction(135, 10**7)
    assert res.efficiency_holds
    # 6-dp display values use ROUND_HALF_EVEN
    assert res.values_display["a"] == Decimal("0.000012")
    assert res.values_display["b"] == Decimal("0.000014")

    # Same half-even check in coalition table display strings
    s0 = SubsetVerdict((), "PASS", True, (), 0, 0, (), (Decimal("0"),), (), Decimal("0"), None)
    sa = SubsetVerdict(("a",), "PASS", True, ("a",), 0, 0, (), (v_even_low,), ("a",), v_even_low, None)
    sb = SubsetVerdict(("b",), "PASS", True, ("b",), 0, 0, (), (v_even_high,), ("b",), v_even_high, None)
    sab = SubsetVerdict(("a", "b"), "PASS", True, ("a", "b"), 1, 0, (), (v_both,), ("a", "b"), v_both, None)
    cv = CaseVerdict("PASS", ("a", "b"), {"": s0, "a": sa, "b": sb, "a,b": sab}, {"subsets": 4})

    table = build_coalition_table("ROUND-TEST", cv)
    t_dict = table.to_dict()
    by_id = {r["coalition_id"]: r for r in t_dict["rows"]}
    assert by_id["a"]["value"] == "0.0000125"
    assert by_id["a"]["value_display"] == "0.000012"
    assert by_id["b"]["value"] == "0.0000135"
    assert by_id["b"]["value_display"] == "0.000014"


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_half_even_rounding_in_evidence_artifact_and_verifier():
    idx = load_benchmark_index(REAL_BENCH)
    cid = "RSC-2026-00010" if "RSC-2026-00010" in idx else sorted(idx)[0]
    lc = load_benchmark_case(REAL_BENCH, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))

    v_even_low = Decimal("0.0000125")
    v_even_high = Decimal("0.0000135")
    v_both = v_even_low + v_even_high

    s0 = SubsetVerdict((), "PASS", True, (), 0, 0, (), (Decimal("0"),), (), Decimal("0"), None)
    sa = SubsetVerdict(("a",), "PASS", True, ("a",), 0, 0, (), (v_even_low,), ("a",), v_even_low, None)
    sb = SubsetVerdict(("b",), "PASS", True, ("b",), 0, 0, (), (v_even_high,), ("b",), v_even_high, None)
    sab = SubsetVerdict(("a", "b"), "PASS", True, ("a", "b"), 1, 0, (), (v_both,), ("a", "b"), v_both, None)
    cv = CaseVerdict("PASS", ("a", "b"), {"": s0, "a": sa, "b": sb, "a,b": sab}, {"subsets": 4})

    art = build_evidence_artifact(lc, cv, benchmark_root=REAL_BENCH)
    assert art["evidence_status"] == "valid"
    assert art["attribution"]["values_display"]["a"] == "0.000012"
    assert art["attribution"]["values_display"]["b"] == "0.000014"
    by_id = {r["coalition_id"]: r for r in art["coalition_table"]["rows"]}
    assert by_id["a"]["value_display"] == "0.000012"
    assert by_id["b"]["value_display"] == "0.000014"

    # Independent verifier accepts the freshly built artifact
    vr = verify_evidence_artifact(art)
    assert vr["valid"] is True, vr["errors"]

    # Independent verifier rejects a tampered display value even with re-signed digest
    tampered = copy.deepcopy(art)
    tampered["attribution"]["values_display"]["b"] = "0.000013"
    tampered["evidence_sha256"] = sha256_canonical({k: v for k, v in tampered.items() if k != "evidence_sha256"})
    vr_bad = verify_evidence_artifact(tampered)
    assert vr_bad["valid"] is False
    assert vr_bad["checks"]["shapley_reverified"] is False


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_all_attributable_benchmark_cases_match_provisional_shapley_exactly():
    idx = load_benchmark_index(REAL_BENCH)
    attributable = 0
    for cid in sorted(idx):
        lc = load_benchmark_case(REAL_BENCH, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if not cv.attribution_allowed:
            continue
        attributable += 1
        prod = compute_shapley_from_verdict(cv)
        prov = provisional_shapley(cv.players, cv.coalition_values())
        assert prod.is_valid and prod.efficiency_holds, cid
        assert prod.values_display == prov, f"{cid}: {prod.values_display} != {prov}"
    assert attributable == 49
