"""Phase 4 tests: Deterministic evidence artifact generation and validation."""
import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from attribution.coalitions import build_coalition_table
from attribution.evidence import (
    EVIDENCE_SCHEMA_VERSION,
    build_evidence_artifact,
    export_evidence_json,
    verify_evidence_digest,
)
from attribution.shapley import compute_shapley_from_verdict
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def _find_case(root: Path, classification: str):
    idx = load_benchmark_index(root)
    for cid in sorted(idx):
        lc = load_benchmark_case(root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if cv.classification == classification:
            return lc, cv
    pytest.skip(f"no {classification} case in benchmark")


def test_valid_evidence_artifact_matches_shapley_and_coalitions(bench_root):
    lc, cv = _find_case(bench_root, "PASS")
    table = build_coalition_table(lc.case_id, cv)
    shap = compute_shapley_from_verdict(cv)
    art = build_evidence_artifact(lc, cv, benchmark_root=bench_root, coalition_table=table, shapley_result=shap)

    assert art["schema_version"] == EVIDENCE_SCHEMA_VERSION
    assert art["evidence_status"] == "valid"
    assert art["case_id"] == lc.case_id
    assert art["source"] == "benchmark (synthetic)"
    assert art["attribution_eligibility"]["eligible"] is True
    assert art["validation"]["all_passed"] is True
    assert art["validation"]["shapley_efficiency_exact"] is True
    assert art["policy_resolution"]["policy_fingerprint"] == lc.policy.policy.fingerprint()
    assert art["policy_resolution"]["case_policy_fingerprint"] == lc.policy.fingerprint()
    assert art["coalition_table"] == table.to_dict()
    assert art["attribution"] == shap.to_dict(include_marginals=True)
    assert art["benchmark"]["oracle_version"] is None
    assert art["benchmark"]["hidden_truth_sha256"] is not None
    assert verify_evidence_digest(art) is True


def test_evidence_artifact_is_deterministic_and_tamper_evident(bench_root):
    lc, cv = _find_case(bench_root, "POLICY_ORDERED")
    a1 = build_evidence_artifact(lc, cv, benchmark_root=bench_root)
    a2 = build_evidence_artifact(lc, cv, benchmark_root=bench_root)
    assert export_evidence_json(a1, pretty=False) == export_evidence_json(a2, pretty=False)
    assert a1["evidence_sha256"] == a2["evidence_sha256"]

    tampered = copy.deepcopy(a1)
    tampered["financial_result"]["realized_loss"] = "999999"
    assert verify_evidence_digest(tampered) is False


def test_blocked_evidence_artifact_is_unavailable_and_has_no_numbers(bench_root):
    lc, cv = _find_case(bench_root, "BLOCKED")
    art = build_evidence_artifact(lc, cv, benchmark_root=bench_root)

    assert art["evidence_status"] == "unavailable"
    assert art["verdict"]["classification"] == "BLOCKED"
    assert art["verdict"]["attribution_allowed"] is False
    assert art["attribution_eligibility"]["eligible"] is False
    assert art["attribution_eligibility"]["status"] == "withheld"
    assert art["attribution_eligibility"]["blocked_reason_codes"]
    assert art["attribution"]["values"] is None
    assert art["attribution"]["values_exact"] is None
    assert art["attribution"]["values_display"] is None
    assert art["attribution"]["marginals"] is None
    assert art["attribution"]["efficiency"] is None
    assert art["financial_result"]["full_coalition_authoritative"] is False
    assert art["financial_result"]["full_coalition_value"] is None
    assert art["validation"]["all_passed"] is True
    assert art["validation"]["no_numeric_shares_when_blocked"] is True
    assert verify_evidence_digest(art) is True


def test_evidence_preserves_exact_decimal_precision(bench_root):
    lc, cv = _find_case(bench_root, "POLICY_ORDERED")
    art = build_evidence_artifact(lc, cv, benchmark_root=bench_root)
    # Every value in financial_result and coalition rows is a string (no floats)
    assert isinstance(art["financial_result"]["observed_net"], str)
    assert isinstance(art["financial_result"]["realized_loss"], str)
    Decimal(art["financial_result"]["observed_net"])
    for r in art["coalition_table"]["rows"]:
        if r["value"] is not None:
            assert isinstance(r["value"], str)
            Decimal(r["value"])
    # Ensure JSON round-trip preserves exact strings
    round_tripped = json.loads(export_evidence_json(art, pretty=False))
    assert round_tripped == art


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_real_benchmark_manifest_metadata_recorded():
    lc, cv = _find_case(REAL_BENCH, "PASS")
    art = build_evidence_artifact(lc, cv, benchmark_root=REAL_BENCH)
    assert art["benchmark"]["generator_version"] == "2.0.0"
    assert art["benchmark"]["num_cases"] == 60
    assert art["benchmark"]["hidden_truth_sha256"] == "2b3b5c49c683063bd7669e8b1926c62a7cc680c784d77eaa030632b0de90c071"
