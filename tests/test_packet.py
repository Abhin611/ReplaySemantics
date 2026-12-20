"""Phase 7 tests: Consolidated downloadable evidence packet + endpoint."""
import copy
from pathlib import Path

import pytest

from attribution.evidence import sha256_canonical
from attribution.hash_chain import verify_chain
from attribution.packet import build_evidence_packet, export_packet_json
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker


def _find_case(root, cls):
    idx = load_benchmark_index(root)
    for cid in sorted(idx):
        lc = load_benchmark_case(root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if cv.classification == cls:
            return lc, cv
    pytest.skip(f"no {cls} case in fixture")


def test_packet_determinism_completeness_and_chain_verification(bench_root):
    lc, cv = _find_case(bench_root, "POLICY_ORDERED")
    p1 = build_evidence_packet(lc, cv, benchmark_root=bench_root, budget=2)
    p2 = build_evidence_packet(lc, cv, benchmark_root=bench_root, budget=2)
    assert export_packet_json(p1, pretty=False) == export_packet_json(p2, pretty=False)
    assert p1["packet_sha256"] == p2["packet_sha256"]
    assert p1["packet_status"] == "valid"
    assert p1["best_coalition"] is not None
    assert p1["best_coalition"]["using_placeholder_uniform_costs"] is True

    # Verify packet hash-chain against embedded sections
    external = {
        "coalition_table": p1["coalition_table"],
        "attribution": p1["attribution"],
        "evidence_artifact": p1["evidence_artifact"],
        "best_coalition": p1["best_coalition"],
        "supporting_calculations": p1["supporting_calculations"],
        "policy_information": p1["policy_information"],
        "validation": p1["validation"],
    }
    vr = verify_chain(p1["hash_chain"]["records"], payloads=external)
    assert vr.valid is True

    # Tamper one field and confirm chain catches it
    tampered = copy.deepcopy(external)
    tampered["supporting_calculations"]["realized_loss"] = "0"
    assert verify_chain(p1["hash_chain"]["records"], payloads=tampered).valid is False

    # Verify packet_sha256
    body = {k: v for k, v in p1.items() if k != "packet_sha256"}
    assert sha256_canonical(body) == p1["packet_sha256"]


def test_blocked_packet_has_no_attribution_or_best_coalition_numbers(bench_root):
    lc, cv = _find_case(bench_root, "BLOCKED")
    pkt = build_evidence_packet(lc, cv, benchmark_root=bench_root, budget=3)
    assert pkt["packet_status"] == "unavailable"
    assert pkt["attribution"]["values"] is None
    assert pkt["best_coalition"]["status"] == "withheld"
    assert pkt["best_coalition"]["best"] is None
    assert pkt["evidence_artifact"]["evidence_status"] == "unavailable"


def test_evidence_packet_api_endpoint(bench_root, tmp_path, monkeypatch):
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
        hdr = {"Authorization": "Bearer pkt_user"}
        assert client.get("/api/cases/RSC-2026-00001/evidence-packet").status_code == 401
        client.post("/api/logs/sample", json={"sample": "benchmark"}, headers=hdr)
        cid = client.get("/api/benchmark/cases", headers=hdr).json()["cases"][0]["case_id"]
        r = client.get(f"/api/cases/{cid}/evidence-packet?budget=2", headers=hdr)
        assert r.status_code == 200, r.text
        assert "attachment" in r.headers.get("content-disposition", "")
        d = r.json()
        assert d["case_id"] == cid and "hash_chain" in d and "packet_sha256" in d
    finally:
        if saved is not None:
            api_module.app.dependency_overrides[api_module.scope_request] = saved
