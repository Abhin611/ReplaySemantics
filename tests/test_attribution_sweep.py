"""Phase 3 full 60-case benchmark sweep verifying invariants I1-I8 on every single case."""
from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from attribution.coalitions import build_coalition_table, export_coalitions_csv, export_coalitions_json
from attribution.evidence import build_evidence_artifact, export_evidence_json, verify_evidence_artifact
from attribution.hash_chain import verify_chain
from attribution.optimizer import find_best_coalition
from attribution.packet import build_evidence_packet, export_packet_json, verify_evidence_packet
from attribution.shapley import compute_shapley_from_verdict
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker
from replay_core.run_case import provisional_shapley

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"

FORBIDDEN_NON_NULL_KEYS = frozenset(
    {"values", "values_display", "values_exact", "marginals", "efficiency", "best", "runner_up"}
)


def _scan_blocked_leaks(obj: Any, path: str = "$") -> list[str]:
    """Recursively prove a serialized BLOCKED output carries no per-player shares, marginals,
    efficiency figures, or selected best coalition."""
    leaks: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            child = f"{path}.{k}"
            if k in FORBIDDEN_NON_NULL_KEYS and v is not None:
                leaks.append(f"{child} leaked non-null value: {v!r}")
            elif k == "alternatives" and isinstance(v, list) and len(v) > 0:
                leaks.append(f"{child} leaked non-empty alternatives")
            elif k == "full_coalition_value" and v is not None:
                leaks.append(f"{child} leaked non-null full_coalition_value")
            else:
                leaks.extend(_scan_blocked_leaks(v, child))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            leaks.extend(_scan_blocked_leaks(item, f"{path}[{i}]"))
    return leaks


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_sweep_all_60_cases_invariants():
    idx = load_benchmark_index(REAL_BENCH)
    assert len(idx) == 60
    seen_classes: set[str] = set()

    for cid in sorted(idx):
        entry = idx[cid]
        lc = load_benchmark_case(REAL_BENCH, cid, max_events=None, max_hops=suggested_max_hops(entry))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        seen_classes.add(cv.classification)

        table = build_coalition_table(cid, cv)
        shap = compute_shapley_from_verdict(cv)
        art = build_evidence_artifact(lc, cv, benchmark_root=REAL_BENCH, coalition_table=table, shapley_result=shap)
        best = find_best_coalition(table, budget=2, policy=lc.policy.policy, correction_ids=lc.model.correction_ids)
        pkt = build_evidence_packet(
            lc, cv, benchmark_root=REAL_BENCH, coalition_table=table, shapley_result=shap, best_coalition_result=best
        )

        # Classification & policy string format (I5: underscore, never hyphen)
        assert cv.classification in ("PASS", "POLICY_ORDERED", "BLOCKED"), cid
        assert art["verdict"]["classification"] == cv.classification, cid
        assert art["verdict"]["attribution_allowed"] == cv.attribution_allowed, cid

        # Verifiers pass on EVERY case
        art_vr = verify_evidence_artifact(art)
        assert art_vr["valid"], f"{cid}: evidence verifier failed: {art_vr['errors']}"
        pkt_vr = verify_evidence_packet(pkt)
        assert pkt_vr["valid"], f"{cid}: packet verifier failed: {pkt_vr['errors']}"

        # Hash chain verifies
        hc = pkt["hash_chain"]
        ext = {
            "coalition_table": pkt["coalition_table"],
            "attribution": pkt["attribution"],
            "evidence_artifact": pkt["evidence_artifact"],
            "best_coalition": pkt["best_coalition"],
            "supporting_calculations": pkt["supporting_calculations"],
            "policy_information": pkt["policy_information"],
            "validation": pkt["validation"],
        }
        cvr = verify_chain(hc["records"], payloads=ext)
        assert cvr.valid, f"{cid}: hash chain failed: {cvr.errors}"

        # JSON and CSV consistency
        j_rows = json.loads(export_coalitions_json(table, pretty=False))["rows"]
        c_rows = list(csv.DictReader(io.StringIO(export_coalitions_csv(table))))
        assert len(j_rows) == len(c_rows) == 2 ** len(cv.players), cid
        for jr, cr in zip(j_rows, c_rows):
            assert jr["coalition_id"] == cr["coalition_id"], cid
            assert (jr["value"] or "") == cr["value"], f"{cid}/{jr['coalition_id']}"

        # Double-build byte determinism
        art2 = build_evidence_artifact(lc, cv, benchmark_root=REAL_BENCH, coalition_table=table, shapley_result=shap)
        pkt2 = build_evidence_packet(
            lc, cv, benchmark_root=REAL_BENCH, coalition_table=table, shapley_result=shap, best_coalition_result=best
        )
        assert export_evidence_json(art, pretty=False) == export_evidence_json(art2, pretty=False), cid
        assert export_packet_json(pkt, pretty=False) == export_packet_json(pkt2, pretty=False), cid

        if cv.attribution_allowed:
            # Valid case invariants: efficiency exact + matches provisional_shapley within 6 dp
            assert shap.is_valid and shap.efficiency_holds, cid
            assert art["evidence_status"] == art["status"] == "valid", cid
            assert pkt["packet_status"] == "valid", cid
            prov = provisional_shapley(cv.players, cv.coalition_values())
            for p in cv.players:
                assert abs(shap.values_display[p] - prov[p]) <= Decimal("0.000001"), f"{cid}/{p}"
        else:
            # BLOCKED case invariants: recursive leak scan (I4)
            assert shap.status == "withheld" and not shap.is_valid, cid
            assert art["evidence_status"] == art["status"] == "unavailable", cid
            assert pkt["packet_status"] == "unavailable", cid
            assert best.status == "withheld" and best.best_coalition_id is None, cid
            assert _scan_blocked_leaks(shap.to_dict()) == [], f"{cid}: shapley leak"
            assert _scan_blocked_leaks(art) == [], f"{cid}: evidence leak"
            assert _scan_blocked_leaks(best.to_dict()) == [], f"{cid}: best-coalition leak"
            assert _scan_blocked_leaks(pkt) == [], f"{cid}: packet leak"
            for cr in c_rows:
                if cr["verdict"] == "BLOCKED":
                    assert cr["value"] == "" and cr["improvement_vs_empty"] == "", f"{cid}/{cr['coalition_id']}"

    assert seen_classes == {"PASS", "POLICY_ORDERED", "BLOCKED"}
