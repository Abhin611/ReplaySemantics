"""
generate_examples.py
--------------------
Member 3 -- Reproducible CLI generating report evidence artifacts and example packets
under `docs/examples/member3/` for one PASS, one POLICY_ORDERED, and one BLOCKED case
actually found in the benchmark.

Usage (PowerShell):
    $env:PYTHONPATH="src"
    python -m attribution.generate_examples --root data/benchmark --out docs/examples/member3
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from attribution.coalitions import build_coalition_table, export_coalitions_csv, export_coalitions_json
from attribution.evidence import build_evidence_artifact, export_evidence_json, verify_evidence_artifact
from attribution.hash_chain import verify_chain
from attribution.optimizer import find_best_coalition
from attribution.packet import build_evidence_packet, export_packet_json, verify_evidence_packet
from attribution.shapley import compute_shapley_from_verdict
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker


def _select_examples(root: Path, preferred: dict[str, str] | None = None) -> dict[str, tuple[Any, Any]]:
    """Find one real benchmark case per verdict (PASS, POLICY_ORDERED, BLOCKED)."""
    idx = load_benchmark_index(root)
    preferred = preferred or {}
    found: dict[str, tuple[Any, Any]] = {}

    for cls, cid in preferred.items():
        if cid in idx:
            lc = load_benchmark_case(root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
            cv = ConfluenceChecker.from_loaded(lc).check_case()
            if cv.classification == cls:
                found[cls] = (lc, cv)

    for cid in sorted(idx):
        if set(found) == {"PASS", "POLICY_ORDERED", "BLOCKED"}:
            break
        lc = load_benchmark_case(root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        if cv.classification not in found:
            # Prefer a 3-player case for PASS if available so worked examples are rich
            if cv.classification == "PASS" and len(cv.players) < 3:
                continue
            found[cv.classification] = (lc, cv)

    # Fallback if no 3-player PASS existed
    if "PASS" not in found:
        for cid in sorted(idx):
            lc = load_benchmark_case(root, cid, max_events=None, max_hops=suggested_max_hops(idx[cid]))
            cv = ConfluenceChecker.from_loaded(lc).check_case()
            if cv.classification == "PASS":
                found["PASS"] = (lc, cv)
                break

    return found


def generate_examples(root: str | Path, out_dir: str | Path, *, budget: int = 2) -> dict[str, Any]:
    root_path = Path(root)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    selected = _select_examples(root_path)
    summary: dict[str, Any] = {"examples": {}}

    for cls in ("PASS", "POLICY_ORDERED", "BLOCKED"):
        if cls not in selected:
            continue
        lc, cv = selected[cls]
        cid = lc.case_id
        tag = cls.lower()
        table = build_coalition_table(cid, cv)
        shap = compute_shapley_from_verdict(cv)
        art = build_evidence_artifact(lc, cv, benchmark_root=root_path, coalition_table=table, shapley_result=shap)
        best = find_best_coalition(table, budget=budget, policy=lc.policy.policy, correction_ids=lc.model.correction_ids)
        pkt = build_evidence_packet(
            lc, cv, benchmark_root=root_path, coalition_table=table, shapley_result=shap, best_coalition_result=best
        )

        ext_payloads = {
            "coalition_table": pkt["coalition_table"],
            "attribution": pkt["attribution"],
            "evidence_artifact": pkt["evidence_artifact"],
            "best_coalition": pkt["best_coalition"],
            "supporting_calculations": pkt["supporting_calculations"],
            "policy_information": pkt["policy_information"],
            "validation": pkt["validation"],
        }
        verification = {
            "case_id": cid,
            "classification": cls,
            "evidence_verification": verify_evidence_artifact(art),
            "packet_verification": verify_evidence_packet(pkt),
            "hash_chain_verification": verify_chain(pkt["hash_chain"]["records"], payloads=ext_payloads).to_dict(),
        }

        prefix = f"{tag}_{cid}"
        (out_path / f"{prefix}_evidence.json").write_text(export_evidence_json(art, pretty=True), encoding="utf-8", newline="\n")
        (out_path / f"{prefix}_coalitions.json").write_text(export_coalitions_json(table, pretty=True), encoding="utf-8", newline="\n")
        (out_path / f"{prefix}_coalitions.csv").write_text(export_coalitions_csv(table), encoding="utf-8", newline="\n")
        (out_path / f"{prefix}_packet.json").write_text(export_packet_json(pkt, pretty=True), encoding="utf-8", newline="\n")
        (out_path / f"{prefix}_verification.json").write_text(
            json.dumps(verification, sort_keys=True, indent=2), encoding="utf-8", newline="\n"
        )

        summary["examples"][cls] = {
            "case_id": cid,
            "players": list(cv.players),
            "num_coalitions": len(table.rows),
            "evidence_status": art["evidence_status"],
            "evidence_sha256": art["evidence_sha256"],
            "packet_sha256": pkt["packet_sha256"],
            "chain_head_hash": pkt["hash_chain"]["head_hash"],
            "all_verifications_passed": (
                verification["evidence_verification"]["valid"]
                and verification["packet_verification"]["valid"]
                and verification["hash_chain_verification"]["valid"]
            ),
        }

    # Illustrative-only remediation cost proposal (NEVER read by production code)
    illustrative = {
        "_notice": "ILLUSTRATIVE ONLY - NEVER read by production code. Proposed starting point for Member 2 review.",
        "currency_note": "Relative remediation effort units (not EUR/INR).",
        "proposed_remediation_costs": {
            "rounding_correction": 1,
            "discount_correction": 2,
            "tax_correction": 3,
            "quantity_correction": 3,
            "currency_correction": 4,
            "price_correction": 5,
            "adjustment_correction": 6,
        },
        "rationale": {
            "rounding_correction": "Automated re-rounding of posting difference.",
            "discount_correction": "Sales-ops / pricing table check.",
            "tax_correction": "Tax-code review with finance compliance.",
            "quantity_correction": "Warehouse / goods-receipt reconciliation.",
            "currency_correction": "Treasury FX rate verification.",
            "price_correction": "Contract-pricing dispute and vendor sign-off.",
            "adjustment_correction": "Manual journal reversal requiring senior approval.",
        },
    }
    (out_path / "ILLUSTRATIVE_remediation_costs.json").write_text(
        json.dumps(illustrative, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out_path / "index.json").write_text(
        json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate Member 3 example evidence artifacts and packets.")
    ap.add_argument("--root", default="data/benchmark")
    ap.add_argument("--out", default="docs/examples/member3")
    ap.add_argument("--budget", type=int, default=2)
    args = ap.parse_args(argv)
    summary = generate_examples(args.root, args.out, budget=args.budget)
    print(json.dumps(summary, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
