"""
evidence.py
-----------
Member 3 -- Deterministic, reproducible evidence artifact generation.

Design rules:
  * Reuses CoalitionTable (coalitions.py), ShapleyResult (shapley.py), and
    Policy.fingerprint() / CasePolicy.fingerprint() (policy_engine/schema.py).
  * Never opens data/benchmark/hidden/truth.json -- reads only public manifest.json
    metadata for benchmark versioning.
  * Distinct forms: evidence_status == "valid" (PASS / POLICY_ORDERED) vs
    evidence_status == "unavailable" (BLOCKED / withheld). Unavailable artifacts
    NEVER carry numeric Shapley values, marginals, or misleading attribution claims.
  * Deterministic canonical JSON serialization + SHA-256 digest (no timestamps or
    random ids inside the hashed payload).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from attribution.coalitions import CoalitionTable, build_coalition_table
from attribution.shapley import ShapleyResult, compute_shapley_from_verdict
from policy_engine.corrections import is_exempt
from replay_core.benchmark_io import LoadedCase
from replay_core.confluence import CaseVerdict
from replay_core.replay import subset_key

EVIDENCE_SCHEMA_VERSION = "1.0.0"
BENCHMARK_SOURCE_LABEL = "benchmark (synthetic)"


def canonical_json(obj: Any) -> str:
    """Deterministic canonical JSON (sorted keys, compact separators, UTF-8 safe)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_canonical(obj: Any) -> str:
    """SHA-256 hex digest of an object's canonical JSON serialization."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def load_benchmark_manifest(benchmark_root: str | Path | None) -> dict[str, Any]:
    """Read public manifest.json only (never hidden/truth.json)."""
    note = (
        "reference_sim.py has no separate version constant; manifest generator_version "
        "and hidden_truth_sha256 identify the benchmark snapshot."
    )
    if benchmark_root is None:
        return {
            "generator_version": None,
            "design": None,
            "seed": None,
            "num_cases": None,
            "hidden_truth_sha256": None,
            "oracle_version": None,
            "oracle_version_note": note,
        }
    manifest_path = Path(benchmark_root) / "manifest.json"
    if not manifest_path.is_file():
        return {
            "generator_version": None,
            "design": None,
            "seed": None,
            "num_cases": None,
            "hidden_truth_sha256": None,
            "oracle_version": None,
            "oracle_version_note": f"manifest.json not found at {manifest_path.name}. {note}",
        }
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {
        "generator_version": data.get("generator_version"),
        "design": data.get("design"),
        "seed": data.get("seed"),
        "num_cases": data.get("num_cases"),
        "hidden_truth_sha256": data.get("hidden_truth_sha256"),
        "oracle_version": None,
        "oracle_version_note": note,
    }


def _candidate_entries(loaded: LoadedCase, verdict: CaseVerdict) -> list[dict[str, Any]]:
    ctx = loaded.model.ctx
    hops = loaded.extraction.event_hops
    players = set(verdict.players)
    entries: list[dict[str, Any]] = []
    for ev in sorted(loaded.extraction.candidate_events, key=lambda e: e.event_id):
        nid = ev.event_id
        ntype = ctx.type_of(nid)
        exempt = is_exempt(nid, ctx)
        if nid in players:
            role = "exempt" if exempt else "effective"
        else:
            role = "context"
        entries.append(
            {
                "event_id": nid,
                "activity": ev.activity,
                "hop": hops.get(nid),
                "node_type": ntype,
                "role": role,
                "correction_id": loaded.model.correction_ids.get(nid),
                "exempt": exempt,
                "is_player": nid in players,
            }
        )
    return entries


def _policy_resolution_block(loaded: LoadedCase, verdict: CaseVerdict) -> dict[str, Any]:
    applied_rules = sorted(
        {r for sv in verdict.subsets.values() if sv.resolution is not None for r in sv.resolution.applied_rules}
    )
    overridden = [
        o
        for sv in sorted(verdict.subsets.values(), key=lambda s: (len(s.subset), tuple(sorted(s.subset))))
        if sv.resolution is not None
        for o in sv.resolution.overridden_rules
    ]
    blocked_subsets = [
        {
            "coalition_id": sv.key,
            "members": list(sorted(sv.subset)),
            "reason_code": sv.resolution.reason_code if sv.resolution is not None else "BLOCKED",
            "unresolved_pairs": [list(p) for p in sorted(sv.resolution.unresolved_pairs)]
            if sv.resolution is not None
            else [],
            "unresolved_fields": list(sorted(sv.resolution.unresolved_fields))
            if sv.resolution is not None
            else [],
        }
        for sv in sorted(verdict.blocked_subsets, key=lambda s: (len(s.subset), tuple(sorted(s.subset))))
    ]
    return {
        "policy_version": loaded.policy.policy.policy_version,
        "policy_fingerprint": loaded.policy.policy.fingerprint(),
        "case_policy_fingerprint": loaded.policy.fingerprint(),
        "applied_rules": applied_rules,
        "overridden_rules": overridden,
        "blocked_subsets": blocked_subsets,
    }


def _financial_result_block(loaded: LoadedCase, verdict: CaseVerdict) -> dict[str, Any]:
    op = loaded.operator()
    full_key = subset_key(sorted(verdict.players))
    full_sv = verdict.subsets.get(full_key)
    authoritative = bool(full_sv is not None and not full_sv.blocked and full_sv.order_used is not None)
    return {
        "currency_note": "Synthetic benchmark units (not EUR).",
        "observed_net": str(op.observed_net),
        "compliant_net": str(op.compliant_net),
        "realized_loss": str(op.observed_loss),
        "observed_breakdown": op.observed_breakdown(),
        "full_coalition_key": full_key,
        "full_coalition_order": list(full_sv.order_used) if authoritative and full_sv is not None else None,
        "full_coalition_value": str(full_sv.value) if authoritative and full_sv is not None and full_sv.value is not None else None,
        "full_coalition_authoritative": authoritative,
    }


def build_evidence_artifact(
    loaded: LoadedCase,
    verdict: CaseVerdict,
    *,
    benchmark_root: str | Path | None = None,
    coalition_table: CoalitionTable | None = None,
    shapley_result: ShapleyResult | None = None,
    include_marginals: bool = True,
) -> dict[str, Any]:
    """Build a deterministic evidence artifact dict for one evaluated case.

    Distinct output forms:
      * evidence_status == "valid" when attribution_allowed and Shapley succeeded.
      * evidence_status == "unavailable" when BLOCKED or attribution withheld.
    """
    table = coalition_table if coalition_table is not None else build_coalition_table(loaded.case_id, verdict)
    shap = shapley_result if shapley_result is not None else compute_shapley_from_verdict(verdict)
    is_valid = bool(verdict.attribution_allowed and shap.is_valid)
    evidence_status = "valid" if is_valid else "unavailable"

    counts = verdict.to_dict(include_subsets=False)["counts"]
    manifest_info = load_benchmark_manifest(benchmark_root)
    policy_block = _policy_resolution_block(loaded, verdict)
    financial_block = _financial_result_block(loaded, verdict)

    # Strict safety invariant: never emit numeric attribution in an unavailable artifact
    shap_dict = shap.to_dict(include_marginals=include_marginals)
    no_numeric_when_blocked = True
    if not is_valid:
        shap_dict["values"] = None
        shap_dict["values_display"] = None
        shap_dict["values_exact"] = None
        shap_dict["marginals"] = None
        shap_dict["efficiency"] = None
        no_numeric_when_blocked = (
            shap_dict["values"] is None
            and shap_dict["values_exact"] is None
            and shap_dict["marginals"] is None
        )

    expected_subsets = 2 ** len(verdict.players)
    table_complete = len(table.rows) == expected_subsets
    efficiency_holds = bool(shap.efficiency_holds) if is_valid else False
    policy_fp_ok = bool(policy_block["policy_fingerprint"] and policy_block["case_policy_fingerprint"])

    validation_checks = [
        {"name": "coalition_table_complete", "passed": table_complete},
        {"name": "policy_fingerprint_present", "passed": policy_fp_ok},
        {"name": "no_numeric_shares_when_blocked", "passed": no_numeric_when_blocked},
    ]
    if is_valid:
        validation_checks.append({"name": "shapley_efficiency_exact", "passed": efficiency_holds})
    else:
        validation_checks.append({"name": "attribution_withheld_for_blocked", "passed": not shap.attribution_allowed})

    body: dict[str, Any] = {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "evidence_status": evidence_status,
        "source": BENCHMARK_SOURCE_LABEL,
        "case_id": loaded.case_id,
        "target_event_id": loaded.extraction.target_event.event_id,
        "benchmark": manifest_info,
        "verdict": {
            "classification": verdict.classification,
            "attribution_allowed": verdict.attribution_allowed,
            "counts": counts,
            "blocked_subset_count": len(verdict.blocked_subsets),
        },
        "attribution_eligibility": {
            "eligible": is_valid,
            "status": "valid" if is_valid else "withheld",
            "reason": None if is_valid else shap.reason,
            "blocked_reason_codes": list(shap.blocked_reason_codes),
        },
        "policy_resolution": policy_block,
        "candidate_events": _candidate_entries(loaded, verdict),
        "coalition_table": table.to_dict(),
        "attribution": shap_dict,
        "financial_result": financial_block,
        "calculation_metadata": {
            "computation_arithmetic": "exact_fraction",
            "money_type": "Decimal",
            "display_decimals": 6,
            "limits": loaded.limits.get("limits"),
            "complete": loaded.limits.get("complete"),
            "partial_reasons": list(loaded.limits.get("partial_reasons", ())),
            "checker_stats": {k: int(v) for k, v in sorted(verdict.stats.items())},
        },
        "validation": {
            "all_passed": all(c["passed"] for c in validation_checks),
            "coalition_table_complete": table_complete,
            "shapley_efficiency_exact": efficiency_holds if is_valid else None,
            "no_numeric_shares_when_blocked": no_numeric_when_blocked,
            "policy_fingerprint_present": policy_fp_ok,
            "checks": validation_checks,
        },
    }
    body["evidence_sha256"] = sha256_canonical(body)
    return body


def export_evidence_json(artifact: dict[str, Any], *, pretty: bool = True) -> str:
    """Serialize an evidence artifact deterministically."""
    if pretty:
        return json.dumps(artifact, sort_keys=True, indent=2, ensure_ascii=False)
    return canonical_json(artifact)


def verify_evidence_digest(artifact: dict[str, Any]) -> bool:
    """Verify an evidence artifact's embedded SHA-256 digest."""
    claimed = artifact.get("evidence_sha256")
    if not claimed or not isinstance(claimed, str):
        return False
    body = {k: v for k, v in artifact.items() if k != "evidence_sha256"}
    return sha256_canonical(body) == claimed
