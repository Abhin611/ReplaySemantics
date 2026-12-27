"""
baselines.py
------------
Member 1 -- the two NAIVE baselines for hypothesis H4 (false-attribution rate).

Both always issue a number and never withhold; neither has a validity gate.

* naive_sequential -- replays every subset in ONE fixed (canonical stage) order, never
  testing whether other legitimate orders disagree, then runs exact Shapley on those
  single-order values. Always reports PASS.
* naive_split      -- ignores interaction entirely: takes v(E) (all corrections applied,
  one canonical order) and splits it equally among the players. Always reports PASS.

Each returns the same prediction dict as `CaseVerdict.prediction`, so
`evaluate.score_case` scores all three systems identically.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Callable, Mapping, Sequence

from policy_engine import apply_correction, compute_net
from policy_engine.loss import compliant_net, loss_of_deviation
from replay_core.replay import ReplayOperator, subset_key
from replay_core.run_case import production_shapley

_Q = Decimal("0.000001")


def _players(op: ReplayOperator) -> tuple[str, ...]:
    return tuple(sorted(op.ctx.active_nodes()))


def naive_sequential(op: ReplayOperator, shapley_fn: Callable = production_shapley) -> dict:
    players = _players(op)
    order = op.canonical_order(players)
    target = compliant_net(op.observed, op.ctx)
    loss_before = loss_of_deviation(target - compute_net(op.observed, op.ctx), op.ctx)
    values: dict[str, Decimal] = {}

    def extend(state, done: tuple[str, ...], start: int) -> None:
        """Every subset in the one canonical order (no order-invariance test), each from the subset it extends."""
        values[subset_key(done)] = loss_before - loss_of_deviation(target - compute_net(state, op.ctx), op.ctx)
        for i in range(start, len(order)):
            extend(apply_correction(state, order[i], op.ctx), (*done, order[i]), i + 1)

    extend(op.observed, (), 0)
    return {
        "classification": "PASS",
        "coalition_values": {k: str(v) for k, v in values.items()},
        "shapley": {k: str(x) for k, x in shapley_fn(players, values).items()},
    }


def naive_split(op: ReplayOperator) -> dict:
    players = _players(op)
    total = op.replay(players).value
    share = (total / len(players)).quantize(_Q) if players else Decimal(0)
    return {
        "classification": "PASS",
        "coalition_values": {subset_key(players): str(total), "": "0"},
        "shapley": {p: str(share) for p in players},
    }
