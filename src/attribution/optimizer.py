"""
optimizer.py
------------
Member 3 -- Cost-constrained best coalition selection over real replay v(S).

Rules:
  * Evaluates feasible coalitions from a CoalitionTable (never recomputes or fakes v(S)).
  * Uses exact Decimal arithmetic for costs, budgets, and financial improvements (no floats).
  * Accepts an explicit `costs` mapping (event_id -> cost) OR derives costs from Member 2's
    Policy.remediation_cost(correction_id).
  * Never assumes cost 1 internally. When every policy correction cost is 1 (current known
    Member 2 blocker in P-2026-Q3-001/002/003), explicitly flags
    `using_placeholder_uniform_costs = True` so the API and UI warn honestly.
  * Refuses cleanly with status="withheld" when the case is BLOCKED.
  * Deterministic tie-breaking:
      1. highest improvement_vs_empty (exact Decimal)
      2. lowest total_cost
      3. smallest coalition size
      4. lexicographically smallest sorted member tuple
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from attribution.coalitions import CoalitionRow, CoalitionTable
from policy_engine.schema import Policy


class OptimizerError(ValueError):
    """Invalid budget or cost configuration passed to the optimizer."""


def _to_dec(x: Decimal | int | str, label: str) -> Decimal:
    if isinstance(x, bool):
        raise TypeError(f"booleans are not valid {label}")
    if isinstance(x, float):
        raise TypeError(f"floats are not allowed for {label}; pass Decimal, int, or str")
    if isinstance(x, Decimal):
        if not x.is_finite():
            raise OptimizerError(f"non-finite value not allowed for {label}: {x!r}")
        return x
    if isinstance(x, int):
        return Decimal(x)
    if isinstance(x, str):
        try:
            d = Decimal(x)
        except InvalidOperation as exc:
            raise OptimizerError(f"invalid decimal string for {label}: {x!r}") from exc
        if not d.is_finite():
            raise OptimizerError(f"non-finite value not allowed for {label}: {x!r}")
        return d
    raise TypeError(f"unsupported type {type(x).__name__} for {label}")


def _dec_str(d: Decimal | None) -> str | None:
    if d is None:
        return None
    if d == 0:
        return "0"
    s = format(d, "f")
    return "0" if s in ("-0", "") else s


def resolve_player_costs(
    players: tuple[str, ...],
    *,
    costs: Mapping[str, Decimal | int | str] | None = None,
    policy: Policy | None = None,
    correction_ids: Mapping[str, str | None] | None = None,
) -> tuple[dict[str, Decimal], str, bool]:
    """Return (event_id -> Decimal cost, cost_source label, using_placeholder_uniform_costs)."""
    if costs is not None:
        out: dict[str, Decimal] = {}
        for p in sorted(players):
            if p not in costs:
                raise OptimizerError(f"missing remediation cost for player {p!r}")
            c = _to_dec(costs[p], f"cost[{p!r}]")
            if c < 0:
                raise OptimizerError(f"remediation cost must be non-negative for {p!r}, got {c}")
            out[p] = c
        return out, "custom", False

    if policy is None or correction_ids is None:
        raise OptimizerError("provide either an explicit `costs` mapping or both `policy` and `correction_ids`")

    out = {}
    for p in sorted(players):
        cid = correction_ids.get(p)
        if not cid:
            raise OptimizerError(f"player {p!r} has no correction_id to look up remediation_cost")
        out[p] = Decimal(policy.remediation_cost(cid))

    all_policy_costs = {c.remediation_cost for c in policy.corrections}
    uniform_ones = bool(all_policy_costs == {1})
    label = (
        "policy (using placeholder uniform costs: all corrections = 1)"
        if uniform_ones
        else f"policy ({policy.policy_version})"
    )
    return out, label, uniform_ones


@dataclass(frozen=True)
class BestCoalitionResult:
    case_id: str
    status: str  # "optimal" | "withheld" | "infeasible"
    budget: Decimal
    cost_source: str
    using_placeholder_uniform_costs: bool
    player_costs: dict[str, Decimal]
    best_coalition_id: str | None
    best_members: tuple[str, ...] | None
    best_cost: Decimal | None
    best_value: Decimal | None
    best_improvement: Decimal | None
    best_order_used: tuple[str, ...] | None
    feasible_count: int
    total_coalitions: int
    skipped_blocked_count: int
    tie_broken: bool
    tied_coalition_ids: tuple[str, ...]
    alternatives: tuple[dict[str, Any], ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "status": self.status,
            "budget": _dec_str(self.budget),
            "cost_source": self.cost_source,
            "using_placeholder_uniform_costs": self.using_placeholder_uniform_costs,
            "cost_warning": (
                "Using placeholder uniform costs (all policy corrections currently have remediation_cost = 1). "
                "Waiting for Member 2 to supply realistic remediation costs."
                if self.using_placeholder_uniform_costs
                else None
            ),
            "player_costs": {k: _dec_str(v) for k, v in sorted(self.player_costs.items())},
            "best": None
            if self.best_coalition_id is None or self.best_members is None
            else {
                "coalition_id": self.best_coalition_id,
                "label": self.best_coalition_id if self.best_coalition_id else "∅",
                "members": list(self.best_members),
                "size": len(self.best_members),
                "total_cost": _dec_str(self.best_cost),
                "value": _dec_str(self.best_value),
                "improvement_vs_empty": _dec_str(self.best_improvement),
                "order_used": list(self.best_order_used) if self.best_order_used is not None else None,
            },
            "counts": {
                "total_coalitions": self.total_coalitions,
                "feasible_coalitions": self.feasible_count,
                "skipped_blocked_coalitions": self.skipped_blocked_count,
            },
            "tie_broken": self.tie_broken,
            "tied_coalition_ids": list(self.tied_coalition_ids),
            "runner_up": self.alternatives[1] if len(self.alternatives) > 1 else None,
            "alternatives": list(self.alternatives),
            "explanation": self.explanation,
            "note": (
                "Coalition selection chooses WHICH corrections to fund under a budget; "
                "it is NOT an execution order or a swap scenario."
            ),
        }


def find_best_coalition(
    table: CoalitionTable,
    budget: Decimal | int | str,
    *,
    costs: Mapping[str, Decimal | int | str] | None = None,
    policy: Policy | None = None,
    correction_ids: Mapping[str, str | None] | None = None,
    top_alternatives: int = 5,
) -> BestCoalitionResult:
    """Select the budget-feasible coalition maximizing improvement_vs_empty deterministically."""
    budget_dec = _to_dec(budget, "budget")
    if budget_dec < 0:
        raise OptimizerError(f"budget must be non-negative, got {budget_dec}")

    player_costs, cost_source, using_placeholder = resolve_player_costs(
        table.players, costs=costs, policy=policy, correction_ids=correction_ids
    )

    if not table.attribution_allowed:
        return BestCoalitionResult(
            case_id=table.case_id,
            status="withheld",
            budget=budget_dec,
            cost_source=cost_source,
            using_placeholder_uniform_costs=using_placeholder,
            player_costs=player_costs,
            best_coalition_id=None,
            best_members=None,
            best_cost=None,
            best_value=None,
            best_improvement=None,
            best_order_used=None,
            feasible_count=0,
            total_coalitions=len(table.rows),
            skipped_blocked_count=table.blocked_count,
            tie_broken=False,
            tied_coalition_ids=(),
            alternatives=(),
            explanation=(
                f"Best-coalition optimization is withheld for {table.case_id}: the case is BLOCKED "
                "because legal correction orders disagree without policy resolution."
            ),
        )

    feasible: list[tuple[CoalitionRow, Decimal, Decimal]] = []
    skipped_blocked = 0
    for row in table.rows:
        if not row.valid or row.value is None:
            skipped_blocked += 1
            continue
        cost = sum((player_costs[m] for m in row.members), Decimal(0))
        if cost <= budget_dec:
            gain = row.improvement_vs_empty if row.improvement_vs_empty is not None else row.value
            feasible.append((row, cost, gain))

    if not feasible:
        return BestCoalitionResult(
            case_id=table.case_id,
            status="infeasible",
            budget=budget_dec,
            cost_source=cost_source,
            using_placeholder_uniform_costs=using_placeholder,
            player_costs=player_costs,
            best_coalition_id=None,
            best_members=None,
            best_cost=None,
            best_value=None,
            best_improvement=None,
            best_order_used=None,
            feasible_count=0,
            total_coalitions=len(table.rows),
            skipped_blocked_count=skipped_blocked,
            tie_broken=False,
            tied_coalition_ids=(),
            alternatives=(),
            explanation=f"No valid coalition is feasible within budget {_dec_str(budget_dec)}.",
        )

    # Sort deterministically: highest gain, lowest cost, fewest members, lex member tuple
    feasible.sort(key=lambda item: (-item[2], item[1], item[0].size, item[0].members))
    best_row, best_cost, best_gain = feasible[0]
    tied = tuple(r.coalition_id for r, _c, g in feasible if g == best_gain)
    tie_broken = len(tied) > 1

    alternatives = tuple(
        {
            "coalition_id": r.coalition_id,
            "label": r.coalition_id if r.coalition_id else "∅",
            "members": list(r.members),
            "size": r.size,
            "total_cost": _dec_str(c),
            "value": _dec_str(r.value),
            "improvement_vs_empty": _dec_str(g),
        }
        for r, c, g in feasible[:top_alternatives]
    )

    label = best_row.coalition_id if best_row.coalition_id else "∅ (empty set)"
    explanation_parts = [
        f"Selected {label} (cost {_dec_str(best_cost)} ≤ budget {_dec_str(budget_dec)}) "
        f"achieving financial improvement {_dec_str(best_gain)} across {len(feasible)} feasible valid coalition(s)."
    ]
    if tie_broken:
        explanation_parts.append(
            f"Tied at maximum improvement with {len(tied)} coalition(s); resolved deterministically "
            "by lowest cost, then fewest members, then lexicographic ID order."
        )
    if len(alternatives) > 1:
        ru = alternatives[1]
        explanation_parts.append(
            f"Runner-up: {ru['label']} (cost {ru['total_cost']}, improvement {ru['improvement_vs_empty']})."
        )
    if using_placeholder:
        explanation_parts.append(
            "Note: using placeholder uniform costs (all policy corrections = 1) pending Member 2's realistic cost table."
        )

    return BestCoalitionResult(
        case_id=table.case_id,
        status="optimal",
        budget=budget_dec,
        cost_source=cost_source,
        using_placeholder_uniform_costs=using_placeholder,
        player_costs=player_costs,
        best_coalition_id=best_row.coalition_id,
        best_members=best_row.members,
        best_cost=best_cost,
        best_value=best_row.value,
        best_improvement=best_gain,
        best_order_used=best_row.order_used,
        feasible_count=len(feasible),
        total_coalitions=len(table.rows),
        skipped_blocked_count=skipped_blocked,
        tie_broken=tie_broken,
        tied_coalition_ids=tied,
        alternatives=alternatives,
        explanation=" ".join(explanation_parts),
    )
