"""Phase 3 hardening tests covering edge cases, adversarial mutations, cross-seed determinism, and all 5 API routes."""
from __future__ import annotations

import copy
import csv
import io
import json
import os
import random
import subprocess
import sys
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest

from attribution.coalitions import CoalitionRow, CoalitionTable, build_coalition_table, export_coalitions_csv, export_coalitions_json
from attribution.evidence import (
    build_evidence_artifact,
    canonical_json,
    sha256_canonical,
    verify_evidence_artifact,
    verify_evidence_digest,
)
from attribution.hash_chain import GENESIS_HASH, build_chain, verify_chain
from attribution.optimizer import OptimizerError, find_best_coalition
from attribution.packet import build_evidence_packet, export_packet_json, verify_evidence_packet
from attribution.shapley import (
    MAX_PLAYERS,
    AttributionError,
    AttributionTooLarge,
    AttributionWithheldError,
    compute_shapley,
    shapley_adapter,
)
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import CaseVerdict, ConfluenceChecker, ConfluenceTooLarge, SubsetVerdict
from replay_core.replay import subset_key

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_BENCH = REPO_ROOT / "data" / "benchmark"
VBFA = REPO_ROOT / "data" / "raw" / "vbfa_o2c_2019_2021_eur.jsonocel"


# --------------------------------------------------------------------------- Shapley edge cases
def test_shapley_all_zero_values():
    v = {subset_key(s): Decimal("0") for r in range(4) for s in combinations(["a", "b", "c"], r)}
    res = compute_shapley(["a", "b", "c"], v, classification="PASS")
    assert res.is_valid
    assert res.values_exact == {"a": Fraction(0), "b": Fraction(0), "c": Fraction(0)}
    assert res.efficiency_holds


def test_shapley_redundancy_game():
    # Any single correction clears the loss of 120
    v = {
        "": Decimal("0"),
        "a": Decimal("120"), "b": Decimal("120"), "c": Decimal("120"),
        "a,b": Decimal("120"), "a,c": Decimal("120"), "b,c": Decimal("120"),
        "a,b,c": Decimal("120"),
    }
    res = compute_shapley(["a", "b", "c"], v, classification="PASS")
    assert res.values_exact == {"a": Fraction(40), "b": Fraction(40), "c": Fraction(40)}
    assert res.efficiency_holds


def test_shapley_negative_total_and_negative_marginals():
    v = {
        "": Decimal("0"),
        "a": Decimal("-10"),
        "b": Decimal("-30"),
        "a,b": Decimal("-50"),
    }
    res = compute_shapley(["a", "b"], v, classification="PASS")
    # phi_a = 0.5*(-10) + 0.5*(-20) = -15 ; phi_b = 0.5*(-30) + 0.5*(-40) = -35
    assert res.values_exact == {"a": Fraction(-15), "b": Fraction(-35)}
    assert res.values_exact["a"] + res.values_exact["b"] == Fraction(-50)
    assert res.efficiency_holds


def test_shapley_extreme_magnitudes_and_mixed_scales():
    tiny = Decimal("0.000001")  # 1E-6
    huge = Decimal("1000000000000")  # 1E+12
    v = {
        "": Decimal("0.0"),
        "a": tiny,
        "b": huge,
        "b,a": huge + tiny,  # unsorted key
    }
    res = compute_shapley(["b", "a"], v, classification="PASS")
    assert res.values_exact["a"] == Fraction(1, 10**6)
    assert res.values_exact["b"] == Fraction(10**12)
    d = res.to_dict()
    assert "e" not in d["values"]["a"].lower()
    assert "e" not in d["values"]["b"].lower()
    assert d["values"]["a"] == "0.000001"
    assert d["values"]["b"] == "1000000000000"

    # Mixed scale equality in duplicate/equivalent keys should not conflict
    v_mixed = {"": Decimal("0"), "a": Decimal("1.0"), "b": Decimal("2.00"), "a,b": Decimal("3.000")}
    r_mixed = compute_shapley(["a", "b"], v_mixed, classification="PASS")
    assert r_mixed.values_exact == {"a": Fraction(1), "b": Fraction(2)}


def test_shapley_rejects_unknown_extra_keys_and_nonfinite_and_invalid_types():
    with pytest.raises(AttributionError):
        compute_shapley(["a"], {"": Decimal(0), "a": Decimal(1), "extra": Decimal(2)})
    with pytest.raises(AttributionError):
        compute_shapley(["a"], {"": Decimal(0), "a": Decimal("NaN")})
    with pytest.raises(AttributionError):
        compute_shapley(["a"], {"": Decimal(0), "a": Decimal("Infinity")})
    with pytest.raises(AttributionError):
        compute_shapley(["a"], {"": Decimal(0), "a": "-Infinity"})
    with pytest.raises(AttributionError):
        compute_shapley(["a"], {123: Decimal(0), "a": Decimal(1)})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        compute_shapley(["a"], {"": False, "a": Decimal(1)})  # type: ignore[dict-item]


def test_shapley_marginals_reconstruct_each_phi_exactly():
    v = {
        "": Decimal("0"),
        "a": Decimal("10"), "b": Decimal("20"), "c": Decimal("5"),
        "a,b": Decimal("45"), "a,c": Decimal("18"), "b,c": Decimal("35"),
        "a,b,c": Decimal("70"),
    }
    res = compute_shapley(["a", "b", "c"], v, classification="PASS")
    for p, terms in res.marginals.items():
        reconstructed = sum((t.weighted_contribution for t in terms), Fraction(0))
        assert reconstructed == res.values_exact[p]
        assert sum((t.weight for t in terms), Fraction(0)) == Fraction(1)


def test_shapley_withheld_exposes_no_grand_or_empty_values():
    v = {"": Decimal("0"), "a": Decimal("10"), "b": Decimal("20"), "a,b": Decimal("30")}
    res = compute_shapley(["a", "b"], v, attribution_allowed=False, classification="BLOCKED")
    d = res.to_dict()
    assert d["status"] == "withheld"
    for k in ("values", "values_display", "values_exact", "empty_coalition_value", "grand_coalition_value", "efficiency", "marginals"):
        assert d[k] is None, k


def test_shapley_n10_succeeds_and_n11_errors():
    players = [f"p{i}" for i in range(MAX_PLAYERS)]
    # Additive game: v(S) = sum of index+1 for each member
    values = {
        subset_key(s): Decimal(sum(int(p[1:]) + 1 for p in s))
        for r in range(len(players) + 1)
        for s in combinations(players, r)
    }
    res = compute_shapley(players, values, classification="PASS")
    assert res.is_valid and res.efficiency_holds
    for p in players:
        assert res.values_exact[p] == Fraction(int(p[1:]) + 1)

    with pytest.raises(AttributionTooLarge):
        compute_shapley([f"p{i}" for i in range(MAX_PLAYERS + 1)], {})


# --------------------------------------------------------------------------- Coalitions edge cases
def test_coalitions_csv_escaping_utf8_and_negative_improvement():
    # Craft a minimal CaseVerdict with negative value and comma-containing reason text
    s_empty = SubsetVerdict((), "PASS", True, (), 0, 0, (), (Decimal("10"),), (), Decimal("10"), None)
    s_a = SubsetVerdict(("e1",), "PASS", True, ("e1",), 0, 0, (), (Decimal("4.5"),), ("e1",), Decimal("4.5"), None)
    cv = CaseVerdict("PASS", ("e1",), {"": s_empty, "e1": s_a}, {"subsets": 2})
    table = build_coalition_table("CASE-ÜTF8", cv)
    row_a = table.get("e1")
    assert row_a is not None
    assert row_a.improvement_vs_empty == Decimal("-5.5")
    csv_text = export_coalitions_csv(table)
    assert "\r\n" not in csv_text
    parsed = list(csv.DictReader(io.StringIO(csv_text)))
    assert parsed[0]["case_id"] == "CASE-ÜTF8"
    assert parsed[1]["improvement_vs_empty"] == "-5.5"
    # Verify JSON/CSV parity
    j = json.loads(export_coalitions_json(table, pretty=False))
    for jr, cr in zip(j["rows"], parsed):
        assert jr["coalition_id"] == cr["coalition_id"]
        assert (jr["value"] or "") == cr["value"]
        assert (jr["improvement_vs_empty"] or "") == cr["improvement_vs_empty"]


# --------------------------------------------------------------------------- Evidence verifier
def test_evidence_verifier_accepts_valid_and_rejects_mutations(bench_root):
    idx = load_benchmark_index(bench_root)
    pass_art = blocked_art = None
    for cid in sorted(idx):
        lc = load_benchmark_case(bench_root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if cv.classification == "PASS" and pass_art is None:
            pass_art = build_evidence_artifact(lc, cv, benchmark_root=bench_root)
        elif cv.classification == "BLOCKED" and blocked_art is None:
            blocked_art = build_evidence_artifact(lc, cv, benchmark_root=bench_root)
        if pass_art and blocked_art:
            break

    assert pass_art is not None and blocked_art is not None
    assert pass_art["status"] == pass_art["evidence_status"] == "valid"
    assert verify_evidence_artifact(pass_art)["valid"] is True
    assert blocked_art["status"] == blocked_art["evidence_status"] == "unavailable"
    assert verify_evidence_artifact(blocked_art)["valid"] is True

    # Malformed non-dict inputs never raise
    for bad in (None, "str", 123, [], {}):
        assert verify_evidence_artifact(bad)["valid"] is False
        assert verify_evidence_digest(bad) is False

    # Mutate Shapley numerator AND re-sign digest -> independent verifier still catches it!
    tampered = copy.deepcopy(pass_art)
    first_p = tampered["attribution"]["players"][0]
    tampered["attribution"]["values_exact"][first_p]["numerator"] = "999999999"
    body = {k: v for k, v in tampered.items() if k != "evidence_sha256"}
    tampered["evidence_sha256"] = sha256_canonical(body)
    vr = verify_evidence_artifact(tampered)
    assert vr["valid"] is False
    assert vr["checks"]["shapley_reverified"] is False

    # Leak numeric share into unavailable artifact and re-sign -> verifier rejects it!
    leaked = copy.deepcopy(blocked_art)
    leaked["attribution"]["values"] = {"e1": "1.0"}
    body_l = {k: v for k, v in leaked.items() if k != "evidence_sha256"}
    leaked["evidence_sha256"] = sha256_canonical(body_l)
    vr_l = verify_evidence_artifact(leaked)
    assert vr_l["valid"] is False
    assert vr_l["checks"]["no_numeric_shares_when_blocked"] is False

    # Mutate schema version
    bad_schema = copy.deepcopy(pass_art)
    bad_schema["schema_version"] = "99.0.0"
    assert verify_evidence_artifact(bad_schema)["valid"] is False


# --------------------------------------------------------------------------- Optimizer edge cases + brute force
def _make_table(players, val_map):
    empty = val_map[()]
    rows = []
    for r in range(len(players) + 1):
        for s in combinations(players, r):
            val = val_map[s]
            rows.append(
                CoalitionRow(
                    case_id="OPT-BF",
                    coalition_id=subset_key(s),
                    members=s,
                    size=len(s),
                    verdict="PASS",
                    valid=True,
                    value=val,
                    improvement_vs_empty=val - empty,
                    agree=True,
                    order_used=s,
                    disagreeing_pairs=(),
                    applied_rules=(),
                    blocked_reason_code=None,
                    blocked_reason=None,
                )
            )
    return CoalitionTable("OPT-BF", "PASS", True, tuple(players), tuple(rows), empty, val_map[tuple(players)], 0)


def test_optimizer_edge_budgets_harmful_exclusion_and_missing_cost():
    table = _make_table(["a", "b"], {(): Decimal(0), ("a",): Decimal(100), ("b",): Decimal(-20), ("a", "b"): Decimal(70)})
    # Harmful correction b is excluded even when budget covers everything
    res = find_best_coalition(table, budget="1000000000000", costs={"a": 10, "b": 5})
    assert res.best_coalition_id == "a"
    assert res.to_dict()["runner_up"]["coalition_id"] == "a,b"
    assert "Runner-up" in res.explanation

    # Budget below cheapest positive coalition picks empty set
    r_low = find_best_coalition(table, budget="9", costs={"a": 10, "b": 10})
    assert r_low.best_coalition_id == "" and r_low.best_cost == Decimal(0)

    # Budget equal to exact subset cost
    r_exact = find_best_coalition(table, budget="10", costs={"a": 10, "b": 5})
    assert r_exact.best_coalition_id == "a"

    # Bad budgets rejected cleanly with OptimizerError
    for bad in ("NaN", "Infinity", "-Infinity", "abc", "", "-1", Decimal("NaN"), Decimal("Infinity")):
        with pytest.raises(OptimizerError):
            find_best_coalition(table, budget=bad, costs={"a": 10, "b": 5})

    # Missing cost rejected
    with pytest.raises(OptimizerError):
        find_best_coalition(table, budget="20", costs={"a": 10})


def test_optimizer_matches_bruteforce_on_seeded_random_cases():
    rng = random.Random(2026)
    for _trial in range(25):
        n = rng.randint(2, 5)
        players = sorted(f"e{i}" for i in range(n))
        costs = {p: Decimal(rng.randint(1, 25)) for p in players}
        val_map = {
            s: Decimal(rng.randint(-50, 200))
            for r in range(n + 1)
            for s in combinations(players, r)
        }
        budget = Decimal(rng.randint(0, sum(int(c) for c in costs.values())))
        table = _make_table(players, val_map)
        res = find_best_coalition(table, budget=budget, costs=costs)

        # Independent brute-force check
        best = None
        for r in range(n + 1):
            for s in combinations(players, r):
                c = sum((costs[p] for p in s), Decimal(0))
                if c > budget:
                    continue
                gain = val_map[s] - val_map[()]
                key = (-gain, c, len(s), s)
                if best is None or key < best[0]:
                    best = (key, s, c, gain)
        assert best is not None
        assert res.best_members == best[1]
        assert res.best_cost == best[2]
        assert res.best_improvement == best[3]


# --------------------------------------------------------------------------- Hash-chain hardening
def test_hash_chain_canonical_unicode_whitespace_and_never_raises():
    # Key order & whitespace invariance
    assert canonical_json({"b": "1", "a": "café"}) == canonical_json({"a": "café", "b": "1"})
    assert verify_chain([]).valid is True
    assert verify_chain([]).first_bad_index is None

    single = build_chain([("only", {"text": "₹100.50", "k": "v"})])
    assert single.verify().valid is True
    assert single.records[0].prev_hash == GENESIS_HASH

    # Truncated tail still valid prefix; swapped prev_hash / inserted record fail
    c = build_chain([("r0", {"v": "1"}), ("r1", {"v": "2"}), ("r2", {"v": "3"})])
    recs = c.to_list(include_payload=True)
    assert verify_chain(recs[:2]).valid is True

    inserted = [recs[0], copy.deepcopy(recs[0]), recs[1], recs[2]]
    vr_ins = verify_chain(inserted)
    assert vr_ins.valid is False and vr_ins.first_bad_index == 1

    swapped_prev = copy.deepcopy(recs)
    swapped_prev[1]["prev_hash"], swapped_prev[2]["prev_hash"] = swapped_prev[2]["prev_hash"], swapped_prev[1]["prev_hash"]
    vr_sw = verify_chain(swapped_prev)
    assert vr_sw.valid is False and vr_sw.first_bad_index == 1

    # Whitespace/unicode change caught
    ws_tamper = copy.deepcopy(single.to_list(include_payload=True))
    ws_tamper[0]["payload"]["text"] = "₹100.50 "
    assert verify_chain(ws_tamper).valid is False

    # Malformed inputs never raise
    for bad in (None, 42, "not-a-chain", {"a": 1}, [None, "x", {"index": True}]):
        res = verify_chain(bad)
        assert res.valid is False
        assert res.first_bad_index is not None

    # Unserializable payload never raises
    bad_payload = copy.deepcopy(single.to_list(include_payload=False))
    bad_payload[0]["payload"] = {1, 2, 3}
    assert verify_chain(bad_payload).valid is False


# --------------------------------------------------------------------------- Packet verifier + PYTHONHASHSEED
def test_packet_verifier_rejects_every_field_edit(bench_root):
    idx = load_benchmark_index(bench_root)
    cid = sorted(idx)[0]
    lc = load_benchmark_case(bench_root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
    cv = ConfluenceChecker.from_loaded(lc).check_case()
    pkt = build_evidence_packet(lc, cv, benchmark_root=bench_root, budget=2)
    assert verify_evidence_packet(pkt)["valid"] is True

    # Malformed non-dict never raises
    for bad in (None, [], "abc", {}):
        assert verify_evidence_packet(bad)["valid"] is False

    # Edit a field in supporting_calculations without re-signing
    t1 = copy.deepcopy(pkt)
    t1["supporting_calculations"]["marginal_term_count"] = 999
    assert verify_evidence_packet(t1)["valid"] is False

    # Edit top-level policy_information and re-sign packet_sha256 -> caught by cross-section & chain
    t2 = copy.deepcopy(pkt)
    t2["policy_information"]["applied_rules"] = ["FAKE"]
    t2["packet_sha256"] = sha256_canonical({k: v for k, v in t2.items() if k != "packet_sha256"})
    assert verify_evidence_packet(t2)["valid"] is False


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_determinism_across_pythonhashseeds():
    code = (
        "from replay_core.benchmark_io import load_benchmark_case, suggested_max_hops, load_benchmark_index; "
        "from replay_core.confluence import ConfluenceChecker; "
        "from attribution.packet import build_evidence_packet, export_packet_json; "
        "from attribution.coalitions import build_coalition_table, export_coalitions_csv; "
        "idx = load_benchmark_index('data/benchmark'); cid = 'RSC-2026-00040'; "
        "lc = load_benchmark_case('data/benchmark', cid, max_events=None, max_hops=suggested_max_hops(idx[cid])); "
        "cv = ConfluenceChecker.from_loaded(lc).check_case(); "
        "pkt = build_evidence_packet(lc, cv, benchmark_root='data/benchmark', budget=2); "
        "csv_s = export_coalitions_csv(build_coalition_table(cid, cv)); "
        "import hashlib; print(hashlib.sha256((export_packet_json(pkt, pretty=False)+csv_s).encode('utf-8')).hexdigest())"
    )
    digests = []
    for seed in ("0", "42", "12345"):
        env = dict(os.environ, PYTHONPATH="src", PYTHONHASHSEED=seed)
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, check=True)
        digests.append(proc.stdout.strip())
    assert len(set(digests)) == 1, f"outputs drifted across PYTHONHASHSEED: {digests}"


# --------------------------------------------------------------------------- Routes hardening (all 5 routes)
def test_all_five_routes_edge_cases_and_error_codes(bench_root, tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("firebase_admin")
    from urllib.parse import quote
    from fastapi.testclient import TestClient
    from api import app as api_module, auth

    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_module, "BENCHMARK_DIR", bench_root)
    monkeypatch.setattr(
        auth, "verify_token",
        lambda tok: (
            (_ for _ in ()).throw(auth.AuthError("Please verify your email address first.", 403))
            if tok.startswith("unverified")
            else (_ for _ in ()).throw(auth.AuthError("Invalid token.", 401))
            if tok == "bad"
            else {"uid": tok, "email": f"{tok}@example.com", "name": tok, "email_verified": True, "firebase": {}}
        ),
    )
    api_module._load_benchmark_case_cached.cache_clear()
    api_module._checked_case_cached.cache_clear()
    saved = api_module.app.dependency_overrides.pop(api_module.scope_request, None)
    try:
        client = TestClient(api_module.app)
        hdr = {"Authorization": "Bearer hard_user"}
        routes = (
            "/api/cases/RSC-2026-00001/attribution",
            "/api/cases/RSC-2026-00001/coalitions",
            "/api/cases/RSC-2026-00001/evidence",
            "/api/cases/RSC-2026-00001/best-coalition",
            "/api/cases/RSC-2026-00001/evidence-packet",
        )
        # 401/403/409 across ALL 5 routes
        for path in routes:
            assert client.get(path).status_code == 401, path
            assert client.get(path, headers={"Authorization": "Bearer bad"}).status_code == 401, path
            assert client.get(path, headers={"Authorization": "Bearer unverified_u"}).status_code == 403, path
            assert client.get(path, headers={"Authorization": "Bearer nolog_u"}).status_code == 409, path

        client.post("/api/logs/sample", json={"sample": "benchmark"}, headers=hdr)
        cases = client.get("/api/benchmark/cases", headers=hdr).json()["cases"]
        cid = cases[0]["case_id"]
        enc = quote(cid, safe="")

        # 404 on unknown case across all 5 routes
        for suffix in ("attribution", "coalitions", "evidence", "best-coalition", "evidence-packet"):
            assert client.get(f"/api/cases/RSC-MISSING/{suffix}", headers=hdr).status_code == 404

        # URL-encoded case id works on all 5 routes
        for suffix in ("attribution", "coalitions", "evidence", "best-coalition?budget=2", "evidence-packet?budget=2"):
            assert client.get(f"/api/cases/{enc}/{suffix}", headers=hdr).status_code == 200, suffix

        # 422 on bad budgets, bad format, out-of-range limits
        for bad_b in ("abc", "-1", "NaN", "Infinity", ""):
            assert client.get(f"/api/cases/{cid}/best-coalition?budget={bad_b}", headers=hdr).status_code == 422, bad_b
        assert client.get(f"/api/cases/{cid}/coalitions?format=xml", headers=hdr).status_code == 422
        assert client.get(f"/api/cases/{cid}/attribution?max_hops=-1", headers=hdr).status_code == 422
        assert client.get(f"/api/cases/{cid}/attribution?max_hops=999", headers=hdr).status_code == 422
        assert client.get(f"/api/cases/{cid}/attribution?max_events=0", headers=hdr).status_code == 422
        assert client.get(f"/api/cases/{cid}/attribution?min_events=-1", headers=hdr).status_code == 422

        # Content-Type & Content-Disposition headers
        rc = client.get(f"/api/cases/{cid}/coalitions?format=csv", headers=hdr)
        assert "text/csv" in rc.headers["content-type"] and f"coalitions-{cid}.csv" in rc.headers["content-disposition"]
        rp = client.get(f"/api/cases/{cid}/evidence-packet?budget=2", headers=hdr)
        assert "application/json" in rp.headers["content-type"] and f"evidence-packet-{cid}.json" in rp.headers["content-disposition"]

        # MAX_PLAYERS / ConfluenceTooLarge -> 422
        def _boom(*a, **k):
            raise ConfluenceTooLarge("too many players")

        monkeypatch.setattr(api_module, "_checked_case_cached", _boom)
        for suffix in ("attribution", "coalitions", "evidence", "best-coalition", "evidence-packet"):
            assert client.get(f"/api/cases/{cid}/{suffix}", headers=hdr).status_code == 422, suffix
    finally:
        if saved is not None:
            api_module.app.dependency_overrides[api_module.scope_request] = saved
