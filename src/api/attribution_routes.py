"""
api/attribution_routes.py
-------------------------
Member 3 -- FastAPI router for production Shapley attribution, coalition tables,
evidence artifacts, cost-constrained best coalitions, and downloadable evidence packets.

Rules enforced:
  * Included in api/app.py via a minimal 2-line hook; inherits `scope_request`
    Firebase Authentication and active-log scoping automatically.
  * Uses the FULL-CASE verdict path (`_checked_case_cached`), the same one the Replay Console uses,
    so coalition values and Shapley shares match the full-case replay pipeline and truth.
  * Reuses `_benchmark_case` for identical 404 (unknown case) and 422 (VBFA / non-benchmark
    or ConfluenceTooLarge) error handling.
  * Never imports or calls reference_sim.py.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from attribution.coalitions import (
    CoalitionTableCache,
    export_coalitions_csv,
)
from attribution.evidence import build_evidence_artifact
from attribution.optimizer import OptimizerError, find_best_coalition
from attribution.packet import build_evidence_packet
from attribution.shapley import AttributionTooLarge, compute_shapley_from_verdict
from policy_engine.corrections import is_exempt
from replay_core.confluence import ConfluenceChecker, ConfluenceTooLarge
from replay_core.ledger import changed_values, explain_fix

router = APIRouter(prefix="/api")

_coalition_cache = CoalitionTableCache(max_entries=1024)


def _core():
    from api import app as core

    return core


def _load_full_checked(case_id: str, max_events: int | None, min_events: int, max_hops: int | None):
    """Load a benchmark case and its FULL active-node CaseVerdict via `_checked_case_cached`."""
    core = _core()
    lim = core._limits(case_id, max_events, min_events, max_hops)
    # Reuse app.py's exact 404/422 gating (active log check, VBFA refusal, missing benchmark)
    core._benchmark_case(case_id, lim)
    try:
        lc, cv = core._checked_case_cached(str(core.BENCHMARK_DIR), case_id, *lim)
    except ConfluenceTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return core, lc, cv, lim


def _cached_table(lc, cv, lim: tuple[Any, ...]):
    key = (lc.case_id, lc.policy.fingerprint(), lim)
    return _coalition_cache.get_or_build(key, lc.case_id, cv)


def _player_metadata(lc, cv) -> list[dict[str, Any]]:
    ctx = lc.model.ctx
    acts = {e.event_id: e.activity for e in lc.extraction.candidate_events}
    hops = lc.extraction.event_hops
    return [
        {
            "event_id": p,
            "activity": acts.get(p, p),
            "node_type": ctx.type_of(p),
            "hop": hops.get(p),
            "correction_id": lc.model.correction_ids.get(p),
            "exempt": is_exempt(p, ctx),
        }
        for p in sorted(cv.players)
    ]


def _blocked_details(cv) -> list[dict[str, Any]]:
    return [
        {
            "coalition_id": sv.key,
            "members": list(sorted(sv.subset)),
            "reason_code": sv.resolution.reason_code if sv.resolution is not None else "BLOCKED",
            "disagreeing_pairs": [list(p) for p in sorted(tuple(sorted(pair)) for pair in sv.disagreeing_pairs)],
            "unresolved_pairs": [list(p) for p in sorted(sv.resolution.unresolved_pairs)]
            if sv.resolution is not None
            else [],
            "unresolved_fields": list(sorted(sv.resolution.unresolved_fields))
            if sv.resolution is not None
            else [],
        }
        for sv in sorted(cv.blocked_subsets, key=lambda s: (len(s.subset), tuple(sorted(s.subset))))
    ]


@router.get("/cases/{case_id}/attribution")
def get_attribution(
    case_id: str,
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Exact Shapley attribution over the full-case confluence verdict."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    try:
        shap = compute_shapley_from_verdict(cv)
    except AttributionTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    table = _cached_table(lc, cv, lim)
    op = lc.operator()
    applied_rules = sorted(
        {r for sv in cv.subsets.values() if sv.resolution is not None for r in sv.resolution.applied_rules}
    )
    return {
        "source": core.BENCHMARK_SOURCE,
        "case_id": lc.case_id,
        "policy_version": lc.policy.policy.policy_version,
        "policy_fingerprint": lc.policy.policy.fingerprint(),
        "applied_rules": applied_rules,
        "limits": lc.limits,
        "verdict": {
            "classification": cv.classification,
            "attribution_allowed": cv.attribution_allowed,
            "counts": cv.to_dict(include_subsets=False)["counts"],
        },
        "blocked_details": _blocked_details(cv),
        "financial_summary": {
            "currency_note": "Synthetic benchmark units (not EUR).",
            "observed_net": str(op.observed_net),
            "compliant_net": str(op.compliant_net),
            "realized_loss": str(op.observed_loss),
        },
        "player_metadata": _player_metadata(lc, cv),
        "attribution": shap.to_dict(include_marginals=True),
        "coalition_summary": {
            "total_coalitions": len(table.rows),
            "valid_coalitions": sum(1 for r in table.rows if r.valid),
            "blocked_coalitions": table.blocked_count,
            "empty_value": table.to_dict(max_rows=0)["empty_value"],
            "full_value": table.to_dict(max_rows=0)["full_value"],
        },
    }


@router.get("/cases/{case_id}/coalitions")
def get_coalitions(
    case_id: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Deterministic coalition table in JSON or CSV."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    table = _cached_table(lc, cv, lim)
    if format == "csv":
        return PlainTextResponse(
            content=export_coalitions_csv(table),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="coalitions-{case_id}.csv"'},
        )
    return {
        "source": core.BENCHMARK_SOURCE,
        "policy_version": lc.policy.policy.policy_version,
        "limits": lc.limits,
        **table.to_dict(max_rows=core.MAX_LISTED_SUBSETS),  # the CSV always has every row
    }


@router.get("/cases/{case_id}/evidence")
def get_evidence(
    case_id: str,
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Deterministic canonical evidence artifact (valid or unavailable)."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    table = _cached_table(lc, cv, lim)
    try:
        shap = compute_shapley_from_verdict(cv)
    except AttributionTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return build_evidence_artifact(
        lc,
        cv,
        benchmark_root=core.BENCHMARK_DIR,
        coalition_table=table,
        shapley_result=shap,
        include_marginals=True,
    )


def _fix_report(lc, cv, members) -> dict[str, Any] | None:
    """What applying the recommended corrections changes, and why the total moves."""
    sv = cv.subsets.get(",".join(sorted(members or [])))
    if not members or sv is None or sv.order_used is None:
        return None
    res = lc.operator().replay(sv.subset, sv.order_used)
    return {
        "order": list(res.order), "total_before": str(res.observed_net), "total_after": str(res.net),
        "loss_after": str(res.loss), "compliant_total": str(res.compliant_net),
        "changed_values": changed_values(lc, res.state), "explanation": explain_fix(lc, res.state),
    }


def _parse_costs(raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise OptimizerError(f"cost entries look like 'e2:5000'; got {part!r}")
        k, v = part.split(":", 1)
        out[k.strip()] = v.strip()
    return out


@router.get("/cases/{case_id}/attribution/what-if")
def get_what_if_attribution(
    case_id: str,
    order: str = Query(..., description="Comma-separated event order to apply, e.g. 'e3,e2'"),
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Exploratory Shapley attribution under an order the user chose. Every coalition is replayed in that order
    (events not named keep their place in the official / canonical order). It is never the official result:
    only the policy-ordered or PASS attribution is."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    chosen = [x.strip() for x in order.split(",") if x.strip()]
    players = tuple(sorted(cv.players))
    bad = [x for x in chosen if x not in players]
    if bad or len(set(chosen)) != len(chosen):
        raise HTTPException(status_code=422, detail=f"order must name distinct correctable events of this case ({', '.join(players)}); got {', '.join(chosen)}")
    op = lc.operator()
    full_sv = cv.subsets.get(",".join(players))
    official = list(full_sv.order_used) if full_sv is not None and full_sv.order_used else None
    base = official or list(op.replay(players).order)
    slots = [i for i, p in enumerate(base) if p in chosen]
    full_order = list(base)
    for i, p in zip(slots, chosen):
        full_order[i] = p
    try:
        values = {k: str(v) for k, v in ConfluenceChecker.from_loaded(lc).values_for_order(
            full_order, cv.groups if cv.split else None).items()}
    except Exception as exc:  # an order that breaks a structural lock
        raise HTTPException(status_code=422, detail=f"This order cannot be replayed: {exc}") from exc
    try:
        from attribution.shapley import compute_shapley
        shap = compute_shapley(players, values, attribution_allowed=True, classification=cv.classification)
    except AttributionTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    official_sub = [p for p in (official or []) if p in chosen]
    is_official = cv.classification == "PASS" or (official is not None and official_sub == chosen)
    return {
        "source": core.BENCHMARK_SOURCE,
        "case_id": lc.case_id,
        "classification": cv.classification,
        "attribution_allowed": cv.attribution_allowed,
        "chosen_order": chosen,
        "full_order": full_order,
        "official_order": official,
        "is_official": is_official,
        "player_metadata": _player_metadata(lc, cv),
        "coalition_values": dict(list(values.items())[:core.MAX_LISTED_SUBSETS]),
        "attribution": shap.to_dict(include_marginals=True),
        "note": ("This order is the one the policy uses, so these numbers equal the official attribution."
                 if is_official else
                 "What-if only: the policy does not use this order, so these numbers are not the official attribution."),
    }


@router.get("/cases/{case_id}/best-coalition")
def get_best_coalition(
    case_id: str,
    budget: str = Query("3", description="Non-negative remediation budget (exact decimal string)"),
    costs: str | None = Query(None, description="Money cost per correction, e.g. 'e2:5000,e3:1200'. Omit for policy costs."),
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Budget-feasible best coalition. With `costs`, the budget is an amount of money and each correction costs
    what the user typed; without it, the policy's remediation costs are used (placeholder 1s are labelled)."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    table = _cached_table(lc, cv, lim)
    try:
        cost_map = _parse_costs(costs) if costs else None
        result = find_best_coalition(
            table,
            budget,
            costs=cost_map,
            policy=None if cost_map is not None else lc.policy.policy,
            correction_ids=None if cost_map is not None else lc.model.correction_ids,
        )
    except (OptimizerError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    out = result.to_dict()
    return {
        "source": core.BENCHMARK_SOURCE,
        "policy_version": lc.policy.policy.policy_version,
        **out,
        "report": _fix_report(lc, cv, (out.get("best") or {}).get("members")),
    }


@router.get("/cases/{case_id}/evidence-packet")
def get_evidence_packet(
    case_id: str,
    budget: str | None = Query(None, description="Optional non-negative remediation budget"),
    max_events: int | None = Query(None, ge=1, le=500),
    min_events: int = Query(3, ge=0, le=500),
    max_hops: int | None = Query(None, ge=1, le=20),
):
    """Consolidated, deterministic, hash-chained downloadable evidence packet."""
    core, lc, cv, lim = _load_full_checked(case_id, max_events, min_events, max_hops)
    table = _cached_table(lc, cv, lim)
    try:
        shap = compute_shapley_from_verdict(cv)
        packet = build_evidence_packet(
            lc,
            cv,
            benchmark_root=core.BENCHMARK_DIR,
            budget=budget,
            coalition_table=table,
            shapley_result=shap,
        )
    except AttributionTooLarge as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (OptimizerError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JSONResponse(
        content=packet,
        headers={"Content-Disposition": f'attachment; filename="evidence-packet-{case_id}.json"'},
    )
