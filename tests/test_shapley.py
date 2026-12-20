"""Phase 2 tests: Production exact Shapley attribution."""
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from attribution.shapley import (
    MAX_PLAYERS,
    AttributionError,
    AttributionTooLarge,
    AttributionWithheldError,
    compute_shapley,
    compute_shapley_from_verdict,
    shapley_adapter,
)
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker
from replay_core.run_case import provisional_shapley

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def test_single_player():
    v = {"": Decimal("0"), "e1": Decimal("125.50")}
    res = compute_shapley(["e1"], v, classification="PASS")
    assert res.is_valid
    assert res.values_exact == {"e1": Fraction(251, 2)}
    assert res.values == {"e1": Decimal("125.5")}
    assert res.values_display == {"e1": Decimal("125.500000")}
    assert res.efficiency_holds
    assert len(res.marginals["e1"]) == 1
    assert res.marginals["e1"][0].weight == Fraction(1, 1)


def test_two_independent_players():
    v = {
        "": Decimal("0"),
        "a": Decimal("40"),
        "b": Decimal("60"),
        "a,b": Decimal("100"),
    }
    res = compute_shapley(["b", "a"], v, classification="PASS")
    assert res.players == ("a", "b")
    assert res.values_exact == {"a": Fraction(40), "b": Fraction(60)}
    assert res.efficiency_holds


def test_three_players_asymmetric_exact_fraction():
    # Gives repeating thirds in exact Fraction: testing exact precision
    v = {
        "": Decimal("0"),
        "a": Decimal("0"),
        "b": Decimal("0"),
        "c": Decimal("0"),
        "a,b": Decimal("0"),
        "a,c": Decimal("0"),
        "b,c": Decimal("0"),
        "a,b,c": Decimal("100"),
    }
    res = compute_shapley(["a", "b", "c"], v, classification="PASS")
    assert res.values_exact == {"a": Fraction(100, 3), "b": Fraction(100, 3), "c": Fraction(100, 3)}
    assert sum(res.values_exact.values()) == Fraction(100)  # strictly exact!
    assert res.efficiency_holds
    assert res.to_dict()["values_exact"]["a"]["ratio"] == "100/3"
    assert res.to_dict()["values_exact"]["a"]["decimal_is_exact"] is False


def test_interacting_players_and_symmetry():
    # Worked example: v(a)=v(b)=0, v(a,b)=184500
    v = {"": Decimal("0"), "a": Decimal("0"), "b": Decimal("0"), "a,b": Decimal("184500")}
    res = compute_shapley(["a", "b"], v, classification="PASS")
    assert res.values_exact["a"] == res.values_exact["b"] == Fraction(92250)
    assert res.values_display == {"a": Decimal("92250.000000"), "b": Decimal("92250.000000")}
    assert res.efficiency_holds


def test_zero_dummy_player():
    v = {
        "": Decimal("0"),
        "a": Decimal("50"),
        "d": Decimal("0"),
        "a,d": Decimal("50"),
    }
    res = compute_shapley(["a", "d"], v, classification="PASS")
    assert res.values_exact == {"a": Fraction(50), "d": Fraction(0)}
    assert res.efficiency_holds


def test_negative_contribution():
    # Player b harms the coalition value
    v = {
        "": Decimal("0"),
        "a": Decimal("100"),
        "b": Decimal("-20"),
        "a,b": Decimal("70"),
    }
    res = compute_shapley(["a", "b"], v, classification="PASS")
    # phi_a = 0.5*(100-0) + 0.5*(70-(-20)) = 50 + 45 = 95
    # phi_b = 0.5*(-20-0) + 0.5*(70-100) = -10 - 15 = -25
    assert res.values_exact == {"a": Fraction(95), "b": Fraction(-25)}
    assert res.values_exact["a"] + res.values_exact["b"] == Fraction(70)
    assert res.efficiency_holds


def test_empty_player_set():
    res = compute_shapley([], {"": Decimal("0")}, classification="PASS")
    assert res.is_valid
    assert res.players == ()
    assert res.values_exact == {}
    assert res.efficiency_holds


def test_blocked_and_none_refusal():
    v_with_none = {
        "": Decimal("0"),
        "a": Decimal("10"),
        "b": Decimal("20"),
        "a,b": None,
    }
    res1 = compute_shapley(["a", "b"], v_with_none, attribution_allowed=True, classification="PASS")
    assert res1.status == "withheld"
    assert not res1.is_valid
    assert res1.values is None and res1.values_exact is None and res1.marginals is None
    assert "unavailable" in res1.reason.lower() or "blocked" in res1.reason.lower()

    v_clean = {"": Decimal("0"), "a": Decimal("10"), "b": Decimal("20"), "a,b": Decimal("30")}
    res2 = compute_shapley(
        ["a", "b"], v_clean, attribution_allowed=False, classification="BLOCKED",
        blocked_reason_codes=["ORDERS_DISAGREE_NO_POLICY_ORDER"],
    )
    assert res2.status == "withheld"
    assert res2.values is None
    assert res2.blocked_reason_codes == ("ORDERS_DISAGREE_NO_POLICY_ORDER",)

    with pytest.raises(AttributionWithheldError):
        shapley_adapter(["a", "b"], v_with_none)


def test_policy_ordered_case_computes_normally():
    v = {"": Decimal("0"), "e1": Decimal("20"), "e2": Decimal("10"), "e1,e2": Decimal("35")}
    res = compute_shapley(["e1", "e2"], v, attribution_allowed=True, classification="POLICY_ORDERED")
    assert res.is_valid
    assert res.classification == "POLICY_ORDERED"
    assert res.values_exact == {"e1": Fraction(45, 2), "e2": Fraction(25, 2)}
    assert res.efficiency_holds


def test_rejects_floats_duplicates_missing_and_too_large():
    with pytest.raises(TypeError):
        compute_shapley(["a"], {"": 0.0, "a": 1.5})
    with pytest.raises(AttributionError):
        compute_shapley(["a", "a"], {"": Decimal(0), "a": Decimal(1)})
    with pytest.raises(AttributionError):
        compute_shapley(["a", "b"], {"": Decimal(0), "a": Decimal(1)})
    with pytest.raises(AttributionTooLarge):
        compute_shapley([f"e{i}" for i in range(MAX_PLAYERS + 1)], {})


def test_reproducibility_independent_of_input_order():
    v1 = {"": Decimal("0"), "a": Decimal("12.34"), "b": Decimal("5.67"), "c": Decimal("8.90"),
          "a,b": Decimal("19.00"), "a,c": Decimal("22.00"), "b,c": Decimal("15.00"), "a,b,c": Decimal("30.00")}
    v2 = {"c,b,a": Decimal("30.00"), "c,b": Decimal("15.00"), "c,a": Decimal("22.00"), "b,a": Decimal("19.00"),
          "c": Decimal("8.90"), "b": Decimal("5.67"), "a": Decimal("12.34"), "": Decimal("0")}
    r1 = compute_shapley(["c", "b", "a"], v1, classification="PASS").to_dict()
    r2 = compute_shapley(["a", "c", "b"], v2, classification="PASS").to_dict()
    assert r1 == r2


def test_real_benchmark_cases_match_provisional_shapley(bench_root):
    idx = load_benchmark_index(bench_root)
    saw_valid = saw_blocked = False
    for cid in sorted(idx)[:12]:
        entry = idx[cid]
        lc = load_benchmark_case(bench_root, cid, max_events=None, max_hops=suggested_max_hops(entry))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        res = compute_shapley_from_verdict(cv)
        if not cv.attribution_allowed:
            saw_blocked = True
            assert res.status == "withheld"
            assert res.values is None
            continue
        saw_valid = True
        assert res.is_valid and res.efficiency_holds
        prov = provisional_shapley(cv.players, cv.coalition_values())
        adap = shapley_adapter(cv.players, cv.coalition_values())
        for p in cv.players:
            assert abs(adap[p] - prov[p]) <= Decimal("0.000001"), (cid, p)
    assert saw_valid or saw_blocked


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_60_case_benchmark_pass_policy_ordered_and_blocked():
    idx = load_benchmark_index(REAL_BENCH)
    # Pick one PASS, one POLICY_ORDERED, one BLOCKED from the real 60-case benchmark
    found = {}
    for cid in sorted(idx):
        if len(found) == 3:
            break
        lc = load_benchmark_case(REAL_BENCH, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if cv.classification not in found:
            found[cv.classification] = (cid, cv)
    assert set(found) == {"PASS", "POLICY_ORDERED", "BLOCKED"}
    for cls, (cid, cv) in found.items():
        res = compute_shapley_from_verdict(cv)
        if cls == "BLOCKED":
            assert res.status == "withheld" and res.values is None
        else:
            assert res.is_valid and res.efficiency_holds, cid
            prov = provisional_shapley(cv.players, cv.coalition_values())
            for p in cv.players:
                assert abs(res.values_display[p] - prov[p]) <= Decimal("0.000001"), (cid, p)
