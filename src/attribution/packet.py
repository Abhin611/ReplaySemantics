"""
packet.py
---------
Member 3 -- Consolidated, reproducible, downloadable evidence packet.

Combines:
  * Attribution result (exact Shapley or clean withheld refusal)
  * Coalition table
  * Evidence artifact
  * Cost-constrained best coalition (when budget is provided)
  * Supporting calculations (financial breakdown, policy provenance, validation checks)
  * Tamper-evident SHA-256 hash chain over every component
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

from attribution.coalitions import CoalitionTable, build_coalition_table
from attribution.evidence import (
    BENCHMARK_SOURCE_LABEL,
    EVIDENCE_SCHEMA_VERSION,
    build_evidence_artifact,
    canonical_json,
    sha256_canonical,
    verify_evidence_artifact,
)
from attribution.hash_chain import GENESIS_HASH, HASH_ALGORITHM, build_chain, verify_chain
from attribution.optimizer import BestCoalitionResult, find_best_coalition
from attribution.shapley import ShapleyResult, compute_shapley_from_verdict
from replay_core.benchmark_io import LoadedCase
from replay_core.confluence import CaseVerdict

PACKET_SCHEMA_VERSION = "1.0.0"


def build_evidence_packet(
    loaded: LoadedCase,
    verdict: CaseVerdict,
    *,
    benchmark_root: str | Path | None = None,
    budget: Decimal | int | str | None = None,
    costs: Mapping[str, Decimal | int | str] | None = None,
    coalition_table: CoalitionTable | None = None,
    shapley_result: ShapleyResult | None = None,
    best_coalition_result: BestCoalitionResult | None = None,
) -> dict[str, Any]:
    """Build a deterministic, hash-chained consolidated evidence packet."""
    table = coalition_table if coalition_table is not None else build_coalition_table(loaded.case_id, verdict)
    shap = shapley_result if shapley_result is not None else compute_shapley_from_verdict(verdict)
    artifact = build_evidence_artifact(
        loaded,
        verdict,
        benchmark_root=benchmark_root,
        coalition_table=table,
        shapley_result=shap,
        include_marginals=True,
    )

    best_dict: dict[str, Any] | None = None
    if best_coalition_result is not None:
        best_dict = best_coalition_result.to_dict()
    elif budget is not None:
        best_dict = find_best_coalition(
            table,
            budget,
            costs=costs,
            policy=None if costs is not None else loaded.policy.policy,
            correction_ids=None if costs is not None else loaded.model.correction_ids,
        ).to_dict()

    supporting_calculations = {
        "observed_breakdown": artifact["financial_result"]["observed_breakdown"],
        "observed_net": artifact["financial_result"]["observed_net"],
        "compliant_net": artifact["financial_result"]["compliant_net"],
        "realized_loss": artifact["financial_result"]["realized_loss"],
        "full_coalition_value": artifact["financial_result"]["full_coalition_value"],
        "full_coalition_order": artifact["financial_result"]["full_coalition_order"],
        "marginal_term_count": (
            sum(len(terms) for terms in (artifact["attribution"]["marginals"] or {}).values())
            if artifact["attribution"]["marginals"] is not None
            else 0
        ),
        "checker_stats": artifact["calculation_metadata"]["checker_stats"],
    }

    policy_info = artifact["policy_resolution"]
    validation_summary = artifact["validation"]

    chain_items: list[tuple[str, Any]] = [
        ("coalition_table", artifact["coalition_table"]),
        ("attribution", artifact["attribution"]),
        ("evidence_artifact", artifact),
    ]
    if best_dict is not None:
        chain_items.append(("best_coalition", best_dict))
    chain_items.append(("supporting_calculations", supporting_calculations))
    chain_items.append(("policy_information", policy_info))
    chain_items.append(("validation", validation_summary))

    chain = build_chain(chain_items)

    body: dict[str, Any] = {
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "evidence_schema_version": EVIDENCE_SCHEMA_VERSION,
        "source": BENCHMARK_SOURCE_LABEL,
        "case_id": loaded.case_id,
        "packet_status": artifact["evidence_status"],
        "verdict": artifact["verdict"],
        "benchmark": artifact["benchmark"],
        "attribution": artifact["attribution"],
        "coalition_table": artifact["coalition_table"],
        "evidence_artifact": artifact,
        "best_coalition": best_dict,
        "supporting_calculations": supporting_calculations,
        "policy_information": policy_info,
        "validation": validation_summary,
        "hash_chain": {
            "algorithm": HASH_ALGORITHM,
            "genesis_hash": GENESIS_HASH,
            "head_hash": chain.head_hash,
            "length": len(chain.records),
            "records": chain.to_list(include_payload=False),
        },
    }
    body["packet_sha256"] = sha256_canonical(body)
    return body


def export_packet_json(packet: dict[str, Any], *, pretty: bool = True) -> str:
    if pretty:
        return json.dumps(packet, sort_keys=True, indent=2, ensure_ascii=False)
    return canonical_json(packet)


_REQUIRED_PACKET_KEYS = (
    "packet_schema_version",
    "evidence_schema_version",
    "source",
    "case_id",
    "packet_status",
    "verdict",
    "benchmark",
    "attribution",
    "coalition_table",
    "evidence_artifact",
    "best_coalition",
    "supporting_calculations",
    "policy_information",
    "validation",
    "hash_chain",
    "packet_sha256",
)


def verify_evidence_packet(packet: Any) -> dict[str, Any]:
    """Independently verify a consolidated evidence packet without raising on malformed input.

    Checks:
      * Required top-level sections and schema version
      * packet_sha256 canonical digest
      * Embedded evidence_artifact via verify_evidence_artifact()
      * Cross-section equality between top-level sections and evidence_artifact
      * Hash-chain integrity across every section
      * supporting_calculations consistency
      * BLOCKED / unavailable packets expose no numeric attribution or best coalition
    """
    errors: list[str] = []
    checks: dict[str, bool] = {}

    if not isinstance(packet, dict):
        return {"valid": False, "checks": {"is_dict": False}, "errors": ["packet must be a JSON object"]}
    checks["is_dict"] = True

    missing = [k for k in _REQUIRED_PACKET_KEYS if k not in packet]
    checks["required_sections"] = not missing
    if missing:
        errors.append(f"missing required packet keys: {missing}")

    if packet.get("packet_schema_version") != PACKET_SCHEMA_VERSION:
        checks["schema_version"] = False
        errors.append(f"unsupported packet_schema_version: {packet.get('packet_schema_version')!r}")
    else:
        checks["schema_version"] = True

    try:
        claimed = packet.get("packet_sha256")
        body = {k: v for k, v in packet.items() if k != "packet_sha256"}
        digest_ok = isinstance(claimed, str) and sha256_canonical(body) == claimed
    except (TypeError, ValueError):
        digest_ok = False
    checks["packet_digest_valid"] = digest_ok
    if not digest_ok:
        errors.append("packet_sha256 digest mismatch")

    art = packet.get("evidence_artifact")
    art_res = verify_evidence_artifact(art)
    checks["evidence_artifact_valid"] = bool(art_res["valid"])
    if not art_res["valid"]:
        errors.extend(f"evidence_artifact: {e}" for e in art_res["errors"])

    if isinstance(art, dict):
        pairs = (
            ("verdict", "verdict"),
            ("benchmark", "benchmark"),
            ("attribution", "attribution"),
            ("coalition_table", "coalition_table"),
            ("policy_information", "policy_resolution"),
            ("validation", "validation"),
        )
        cross_ok = True
        for pk, ak in pairs:
            if packet.get(pk) != art.get(ak):
                cross_ok = False
                errors.append(f"packet.{pk} does not match evidence_artifact.{ak}")
        if packet.get("packet_status") != art.get("evidence_status"):
            cross_ok = False
            errors.append("packet_status does not match evidence_artifact.evidence_status")
        checks["cross_section_consistent"] = cross_ok

        # Check supporting_calculations matches artifact financial_result & marginals
        sc = packet.get("supporting_calculations")
        fin = art.get("financial_result")
        sc_ok = isinstance(sc, dict) and isinstance(fin, dict)
        if sc_ok:
            for k in ("observed_breakdown", "observed_net", "compliant_net", "realized_loss", "full_coalition_value", "full_coalition_order"):
                if sc.get(k) != fin.get(k):
                    sc_ok = False
                    errors.append(f"supporting_calculations.{k} does not match financial_result.{k}")
            m = art.get("attribution", {}).get("marginals") if isinstance(art.get("attribution"), dict) else None
            expected_terms = sum(len(v) for v in m.values()) if isinstance(m, dict) else 0
            if sc.get("marginal_term_count") != expected_terms:
                sc_ok = False
                errors.append("supporting_calculations.marginal_term_count mismatch")
        else:
            errors.append("supporting_calculations must be a dict")
        checks["supporting_calculations_consistent"] = sc_ok
    else:
        checks["cross_section_consistent"] = False
        checks["supporting_calculations_consistent"] = False

    # Verify hash-chain across embedded sections
    hc = packet.get("hash_chain")
    if isinstance(hc, dict) and isinstance(hc.get("records"), list):
        external: dict[str, Any] = {
            "coalition_table": packet.get("coalition_table"),
            "attribution": packet.get("attribution"),
            "evidence_artifact": packet.get("evidence_artifact"),
            "supporting_calculations": packet.get("supporting_calculations"),
            "policy_information": packet.get("policy_information"),
            "validation": packet.get("validation"),
        }
        if packet.get("best_coalition") is not None:
            external["best_coalition"] = packet.get("best_coalition")
        vr = verify_chain(hc["records"], payloads=external)
        chain_ok = (
            vr.valid
            and vr.head_hash == hc.get("head_hash")
            and vr.length == hc.get("length")
            and hc.get("algorithm") == HASH_ALGORITHM
        )
        checks["hash_chain_valid"] = chain_ok
        if not chain_ok:
            errors.append(f"hash_chain verification failed (first_bad_index={vr.first_bad_index})")
    else:
        checks["hash_chain_valid"] = False
        errors.append("hash_chain missing or malformed")

    # BLOCKED / unavailable safety check on best_coalition
    if packet.get("packet_status") == "unavailable":
        bc = packet.get("best_coalition")
        bc_ok = bc is None or (isinstance(bc, dict) and bc.get("status") == "withheld" and bc.get("best") is None)
        checks["blocked_best_coalition_safe"] = bc_ok
        if not bc_ok:
            errors.append("unavailable packet must not carry a selected best_coalition")

    return {"valid": len(errors) == 0, "checks": checks, "errors": errors}
