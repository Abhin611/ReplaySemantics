"""Phase 5 tests: Attribution API routes, auth enforcement, and full-case verdict consistency."""
import csv
import io
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("firebase_admin")

from fastapi.testclient import TestClient  # noqa: E402

from api import app as api_module  # noqa: E402
from api import auth  # noqa: E402
from attribution.evidence import verify_evidence_digest  # noqa: E402

VBFA = Path(__file__).resolve().parents[1] / "data" / "raw" / "vbfa_o2c_2019_2021_eur.jsonocel"


def _verify(token):
    if token.startswith("unverified"):
        raise auth.AuthError("Please verify your email address first.", 403)
    if token == "bad":
        raise auth.AuthError("Your sign-in has expired or is not valid. Please sign in again.")
    return {
        "uid": token,
        "email": f"{token}@example.com",
        "name": token.title(),
        "email_verified": True,
        "firebase": {"sign_in_provider": "password"},
    }


def _hdr(user="rohit"):
    return {"Authorization": f"Bearer {user}"}


@pytest.fixture()
def auth_client(bench_root, tmp_path, monkeypatch):
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_module, "BENCHMARK_DIR", bench_root)
    monkeypatch.setattr(auth, "verify_token", _verify)
    api_module._load_benchmark_case_cached.cache_clear()
    api_module._checked_case_cached.cache_clear()
    # Explicitly ensure scope_request is NOT overridden for auth checks
    saved = api_module.app.dependency_overrides.pop(api_module.scope_request, None)
    try:
        yield TestClient(api_module.app)
    finally:
        if saved is not None:
            api_module.app.dependency_overrides[api_module.scope_request] = saved


def _open_benchmark(client, user="rohit"):
    r = client.post("/api/logs/sample", json={"sample": "benchmark"}, headers=_hdr(user))
    assert r.status_code == 200, r.text


def _find_case_id(client, classification):
    for c in client.get("/api/benchmark/cases", headers=_hdr()).json()["cases"]:
        d = client.get(f"/api/cases/{c['case_id']}/attribution", headers=_hdr()).json()
        if d["verdict"]["classification"] == classification:
            return c["case_id"]
    pytest.skip(f"no {classification} case in fixture")


def test_auth_enforced_on_attribution_routes(auth_client):
    for path in (
        "/api/cases/RSC-2026-00001/attribution",
        "/api/cases/RSC-2026-00001/coalitions",
        "/api/cases/RSC-2026-00001/evidence",
    ):
        assert auth_client.get(path).status_code == 401
        assert auth_client.get(path, headers=_hdr("bad")).status_code == 401
        assert auth_client.get(path, headers=_hdr("unverified_user")).status_code == 403
        # Valid token but no active log open -> 409
        assert auth_client.get(path, headers=_hdr("nolog_user")).status_code == 409


def test_attribution_coalitions_and_evidence_agree_for_pass_and_policy_ordered(auth_client):
    _open_benchmark(auth_client)
    for cls in ("PASS", "POLICY_ORDERED"):
        cid = _find_case_id(auth_client, cls)
        attr = auth_client.get(f"/api/cases/{cid}/attribution", headers=_hdr()).json()
        coal = auth_client.get(f"/api/cases/{cid}/coalitions", headers=_hdr()).json()
        ev = auth_client.get(f"/api/cases/{cid}/evidence", headers=_hdr()).json()

        assert attr["source"] == "benchmark (synthetic)"
        assert attr["verdict"]["classification"] == cls
        assert attr["verdict"]["attribution_allowed"] is True
        assert attr["attribution"]["status"] == "valid"
        assert attr["attribution"]["efficiency"]["holds"] is True
        assert ev["evidence_status"] == "valid"
        assert ev["attribution"] == attr["attribution"]
        assert ev["coalition_table"]["rows"] == coal["rows"]
        assert verify_evidence_digest(ev) is True

        # CSV export matches JSON coalition rows
        csv_resp = auth_client.get(f"/api/cases/{cid}/coalitions?format=csv", headers=_hdr())
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
        assert len(rows) == len(coal["rows"])
        for cr, jr in zip(rows, coal["rows"]):
            assert cr["coalition_id"] == jr["coalition_id"]
            assert Decimal(cr["value"]) == Decimal(jr["value"])


def test_blocked_case_withholds_attribution_and_evidence(auth_client):
    _open_benchmark(auth_client)
    cid = _find_case_id(auth_client, "BLOCKED")
    attr = auth_client.get(f"/api/cases/{cid}/attribution", headers=_hdr()).json()
    ev = auth_client.get(f"/api/cases/{cid}/evidence", headers=_hdr()).json()

    assert attr["verdict"]["classification"] == "BLOCKED"
    assert attr["verdict"]["attribution_allowed"] is False
    assert attr["attribution"]["status"] == "withheld"
    assert attr["attribution"]["values"] is None
    assert attr["attribution"]["values_exact"] is None
    assert attr["attribution"]["marginals"] is None
    assert ev["evidence_status"] == "unavailable"
    assert ev["attribution"]["values"] is None
    assert ev["validation"]["no_numeric_shares_when_blocked"] is True
    assert verify_evidence_digest(ev) is True


def test_unknown_case_and_vbfa_errors(auth_client):
    _open_benchmark(auth_client)
    assert auth_client.get("/api/cases/RSC-NOPE/attribution", headers=_hdr()).status_code == 404
    assert auth_client.get("/api/cases/RSC-NOPE/coalitions", headers=_hdr()).status_code == 404
    assert auth_client.get("/api/cases/RSC-NOPE/evidence", headers=_hdr()).status_code == 404
    assert auth_client.get("/api/cases/RSC-2026-00001/coalitions?format=xml", headers=_hdr()).status_code == 422

    if VBFA.exists():
        r = auth_client.post("/api/logs/sample", json={"sample": "vbfa"}, headers=_hdr("vbfa_user"))
        assert r.status_code == 200
        rv = auth_client.get("/api/cases/e977/attribution", headers=_hdr("vbfa_user"))
        assert rv.status_code == 422
        assert "benchmark" in rv.json()["detail"].lower()


def test_existing_routes_unchanged_and_full_case_verdict_used(auth_client, bench_root):
    from policy_engine.benchmark.evaluate import load_truth

    _open_benchmark(auth_client)
    truth = load_truth(bench_root)
    cid = next(c for c, t in truth.items() if t["classification"] == "PASS")
    # Existing replay route still works with unchanged shape
    replay = auth_client.get(f"/api/cases/{cid}/replay", headers=_hdr())
    assert replay.status_code == 200
    assert "stage_5_verdict" in replay.json()
    assert replay.json()["stage_5_verdict"]["shapley"] is None  # untouched existing response shape!

    # New attribution route matches full-case sealed truth (NOT ledger view)
    attr = auth_client.get(f"/api/cases/{cid}/attribution", headers=_hdr()).json()
    t_phi = truth[cid]["shapley"]
    for p, t_val in t_phi.items():
        p_val = attr["attribution"]["values_display"][p]
        assert abs(Decimal(p_val) - Decimal(t_val)) <= Decimal("0.001"), (cid, p)
