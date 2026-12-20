"""Phase 6 tests: Cost-constrained best coalition optimizer (with realistic non-unit cost fixtures)."""
from decimal import Decimal

import pytest

from attribution.coalitions import CoalitionRow, CoalitionTable, build_coalition_table
from attribution.optimizer import OptimizerError, find_best_coalition
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker


def _synthetic_table(entries, *, attribution_allowed=True):
    """Build a small CoalitionTable for unit-testing optimizer math with non-unit costs."""
    players = tuple(sorted({m for members, _v, _valid in entries for m in members}))
    empty_val = next((v for members, v, _valid in entries if len(members) == 0), Decimal(0))
    rows = []
    for members, val, valid in sorted(entries, key=lambda e: (len(e[0]), tuple(sorted(e[0])))):
        ms = tuple(sorted(members))
        cid = ",".join(ms)
        gain = (val - empty_val) if (valid and val is not None and empty_val is not None) else None
        rows.append(
            CoalitionRow(
                case_id="TEST-OPT-1",
                coalition_id=cid,
                members=ms,
                size=len(ms),
                verdict="PASS" if valid else "BLOCKED",
                valid=valid,
                value=val if valid else None,
                improvement_vs_empty=gain,
                agree=valid,
                order_used=ms if valid else None,
                disagreeing_pairs=(),
                applied_rules=(),
                blocked_reason_code=None if valid else "BLOCKED",
                blocked_reason=None if valid else "blocked",
            )
        )
    return CoalitionTable(
        case_id="TEST-OPT-1",
        classification="PASS" if attribution_allowed else "BLOCKED",
        attribution_allowed=attribution_allowed,
        players=players,
        rows=tuple(rows),
        empty_value=empty_val,
        full_value=rows[-1].value,
        blocked_count=sum(1 for r in rows if not r.valid),
    )


def test_non_unit_costs_select_optimal_feasible_coalition():
    # Example from MEMBER3_CONTEXT.md: A=10, B=20, C=15, budget=30
    entries = [
        ((), Decimal("0"), True),
        (("A",), Decimal("40"), True),
        (("B",), Decimal("65"), True),
        (("C",), Decimal("55"), True),
        (("A", "B"), Decimal("105"), True),   # cost 30 <= 30 -> gain 105 (winner!)
        (("A", "C"), Decimal("90"), True),    # cost 25 <= 30 -> gain 90
        (("B", "C"), Decimal("120"), True),   # cost 35 > 30 (infeasible)
        (("A", "B", "C"), Decimal("160"), True),  # cost 45 > 30 (infeasible)
    ]
    table = _synthetic_table(entries)
    res = find_best_coalition(table, budget=30, costs={"A": 10, "B": 20, "C": 15})
    assert res.status == "optimal"
    assert res.using_placeholder_uniform_costs is False
    assert res.best_coalition_id == "A,B"
    assert res.best_cost == Decimal("30")
    assert res.best_improvement == Decimal("105")
    assert res.feasible_count == 6


def test_zero_and_tight_budgets():
    entries = [
        ((), Decimal("0"), True),
        (("A",), Decimal("50"), True),
        (("B",), Decimal("80"), True),
        (("A", "B"), Decimal("130"), True),
    ]
    table = _synthetic_table(entries)
    r0 = find_best_coalition(table, budget=0, costs={"A": 10, "B": 20})
    assert r0.status == "optimal" and r0.best_coalition_id == "" and r0.best_cost == Decimal("0")

    r15 = find_best_coalition(table, budget=15, costs={"A": 10, "B": 20})
    assert r15.best_coalition_id == "A" and r15.best_cost == Decimal("10")


def test_deterministic_tie_breaking_prefers_lower_cost_then_smaller_then_lex():
    entries = [
        ((), Decimal("0"), True),
        (("A",), Decimal("50"), True),       # cost 20, size 1
        (("B",), Decimal("50"), True),       # cost 10, size 1 -> wins (lower cost!)
        (("C",), Decimal("50"), True),       # cost 10, size 1 -> B beats C lexicographically
        (("A", "B"), Decimal("50"), True),   # cost 30, size 2
    ]
    table = _synthetic_table(entries)
    res = find_best_coalition(table, budget=30, costs={"A": 20, "B": 10, "C": 10})
    assert res.tie_broken is True
    assert res.best_coalition_id == "B"
    assert res.best_cost == Decimal("10")


def test_blocked_case_is_withheld():
    table = _synthetic_table([((), Decimal("0"), True), (("A",), None, False)], attribution_allowed=False)
    res = find_best_coalition(table, budget=100, costs={"A": 10})
    assert res.status == "withheld"
    assert res.best_coalition_id is None
    assert "blocked" in res.explanation.lower()


def test_policy_placeholder_uniform_costs_are_flagged_honestly(bench_root):
    idx = load_benchmark_index(bench_root)
    cid = sorted(idx)[0]
    lc = load_benchmark_case(bench_root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
    cv = ConfluenceChecker.from_loaded(lc).check_case()
    table = build_coalition_table(cid, cv)
    res = find_best_coalition(table, budget=2, policy=lc.policy.policy, correction_ids=lc.model.correction_ids)
    assert res.using_placeholder_uniform_costs is True
    assert "placeholder uniform costs" in res.cost_source
    assert res.to_dict()["cost_warning"] is not None


def test_rejects_negative_budget_and_floats():
    table = _synthetic_table([((), Decimal("0"), True), (("A",), Decimal("10"), True)])
    with pytest.raises(OptimizerError):
        find_best_coalition(table, budget=-5, costs={"A": 10})
    with pytest.raises(TypeError):
        find_best_coalition(table, budget=10.5, costs={"A": 10})
    with pytest.raises(TypeError):
        find_best_coalition(table, budget=10, costs={"A": 1.5})


def test_best_coalition_api_endpoint_auth_and_flag(bench_root, tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("firebase_admin")
    from fastapi.testclient import TestClient
    from api import app as api_module, auth

    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_module, "BENCHMARK_DIR", bench_root)
    monkeypatch.setattr(
        auth, "verify_token",
        lambda tok: {"uid": tok, "email": f"{tok}@example.com", "name": tok, "email_verified": True, "firebase": {}},
    )
    api_module._load_benchmark_case_cached.cache_clear()
    api_module._checked_case_cached.cache_clear()
    saved = api_module.app.dependency_overrides.pop(api_module.scope_request, None)
    try:
        client = TestClient(api_module.app)
        hdr = {"Authorization": "Bearer opt_user"}
        assert client.get("/api/cases/RSC-2026-00001/best-coalition?budget=2").status_code == 401
        client.post("/api/logs/sample", json={"sample": "benchmark"}, headers=hdr)
        cid = client.get("/api/benchmark/cases", headers=hdr).json()["cases"][0]["case_id"]
        r = client.get(f"/api/cases/{cid}/best-coalition?budget=2", headers=hdr)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["using_placeholder_uniform_costs"] is True
        assert "placeholder uniform costs" in d["cost_warning"]
        assert client.get(f"/api/cases/{cid}/best-coalition?budget=-1", headers=hdr).status_code == 422
    finally:
        if saved is not None:
            api_module.app.dependency_overrides[api_module.scope_request] = saved
