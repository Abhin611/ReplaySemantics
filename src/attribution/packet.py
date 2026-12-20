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
)
from attribution.hash_chain import GENESIS_HASH, HASH_ALGORITHM, build_chain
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
