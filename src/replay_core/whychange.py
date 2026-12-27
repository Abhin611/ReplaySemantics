"""
whychange.py
------------
Member 1 -- WHY a total moved, in plain English and exact numbers.

    explain_change(ctx, before, after, ...)

The total is  net = (gross - discounts + tax) x fx + adjustments + rounding,  so the move between two states of one case
splits exactly into one amount of money per cause (the parts always add up to the whole move):

    price / quantity   change x the old FX rate
    each discount/tax  change of its amount x the old FX rate, split into "its own rate changed" and "the rest"
                       (the amount it is worked out on moved, or the order it ran in changed)
    FX rate            change of the rate x the new subtotal
    adjustments, rounding   as they are

One writer for three screens: Edit Scenario, Best coalition and Analysis. No page works out money itself.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable, Mapping

from policy_engine import CaseState
from policy_engine.domain import (
    ADJUSTMENT, CURRENCY, DISCOUNT, GROSS_PRICE, GROSS_QTY, ROUNDING, TAX, ZERO, D, DomainContext, net_components,
)

from replay_core.explain import fmt_plain, pct

_CENT = Decimal("0.005")


def _m(x: Decimal) -> str:
    x = abs(D(x))
    return f"{x:,.6f}".rstrip("0") if ZERO < x < _CENT else f"{x:,.2f}"


def _raises(x: Decimal) -> str:
    return f"{'raises' if x > 0 else 'lowers'} the invoice total by {_m(x)}"


def _policy_note(before: Decimal, after: Decimal, allowed: Decimal, show) -> str:
    was, now = abs(before - allowed), abs(after - allowed)
    if now == 0:
        return f" This is exactly the policy value ({show(allowed)})."
    if now == was:
        return f" The policy value is {show(allowed)}."
    return f" The policy value is {show(allowed)}, so this moves {'closer to' if now < was else 'further away from'} it."


def explain_change(ctx: DomainContext, before: CaseState, after: CaseState, loss_before: Decimal, loss_after: Decimal,
                   compliant: Decimal, activities: Mapping[str, str] | None = None, names: Mapping[str, str] | None = None,
                   swap: Iterable[str] = (), allowed: Mapping[str, Mapping[str, Any]] | None = None,
                   mode: str = "edit") -> dict[str, Any]:
    """`names`: node id -> how to call it. `allowed`: node id -> its policy-compliant inputs. mode: 'edit' | 'fix'."""
    b, a = before.nodes, after.nodes
    cb, ca = net_components(b, ctx), net_components(a, ctx)
    names, allowed, swap = names or {}, allowed or {}, list(swap)
    who = "You changed" if mode == "edit" else "The fix changes"
    causes: list[dict[str, Any]] = []

    def name(n: str) -> str:
        act = (activities or {}).get(n)
        return names.get(n) or (f"{n} ({act})" if act and act != n else n)

    def add(node: str, kind: str, effect: Decimal, short: str, text: str) -> None:
        if effect != 0 or kind == "edited":
            causes.append({"node": node.split("·")[0], "kind": kind, "effect": effect, "short": short, "text": text})

    fx0 = cb["fx_rate"]
    # price and quantity
    p, q = ctx.nodes_of(GROSS_PRICE), ctx.nodes_of(GROSS_QTY)
    p0 = D(b[p[0]]["unit_price"]) if p else ctx.reference.contract_price
    p1 = D(a[p[0]]["unit_price"]) if p else ctx.reference.contract_price
    q0 = D(b[q[0]]["quantity"]) if q else ctx.reference.ordered_quantity
    q1 = D(a[q[0]]["quantity"]) if q else ctx.reference.ordered_quantity
    for ids, f, v0, v1, eff, word in ((p, "unit_price", p0, p1, (p1 - p0) * q0 * fx0, "unit price"),
                                      (q, "quantity", q0, q1, p1 * (q1 - q0) * fx0, "quantity")):
        if v0 != v1:
            n = ids[0]
            note = _policy_note(v0, v1, D(allowed[n][f]), fmt_plain) if n in allowed else ""
            add(n, "edited", eff, f"the {word} on {name(n)}",
                f"{who} the {word} on {name(n)} from {fmt_plain(v0)} to {fmt_plain(v1)}. "
                f"By itself that {_raises(eff)}.{note}")

    # discounts and tax: the own rate, and everything else that moved the stored amount
    discounts = ctx.nodes_of(DISCOUNT)
    for n in [*discounts, *ctx.nodes_of(TAX)]:
        is_tax = ctx.type_of(n) == TAX
        word, sign = ("tax", 1) if is_tax else ("discount", -1)
        r0, r1 = D(b[n]["rate"]), D(a[n]["rate"])
        m0, m1 = D(b[n]["amount"]), D(a[n]["amount"])
        base1 = ca["gross"]
        if is_tax:
            base1 -= ca["discount"]
        elif ctx.stacking_mode == "multiplicative":
            base1 -= sum((D(a[x]["amount"]) for x in discounts if ctx.slots.get(x, 0) < ctx.slots.get(n, 0)), ZERO)
        own = (r1 - r0) * base1
        rest = (m1 - m0) - own
        if r0 != r1:
            eff = sign * own * fx0
            note = _policy_note(r0, r1, D(allowed[n]["rate"]), pct) if n in allowed else ""
            add(n, "edited", eff, f"the {word} rate on {name(n)}",
                f"{who} the {word} rate on {name(n)} from {pct(r0)} to {pct(r1)}. A {'higher' if r1 > r0 else 'lower'} {word} "
                f"means the customer is billed {'more' if eff > 0 else 'less'}: by itself this {_raises(eff)}.{note}")
        if rest != 0:
            eff = sign * rest * fx0
            grew = "went up" if rest > 0 else "went down"
            if n in swap:
                add(n, "order", eff, f"the order {name(n)} ran in",
                    f"{name(n)} was worked out again in the order you chose, on the values in the books at that moment. "
                    f"Its {word} {grew} by {_m(rest)} because of that, which {_raises(eff)}.")
            elif mode == "fix" and r0 == r1:
                add(n, "order", eff, f"{name(n)} worked out again",
                    f"{name(n)} already had the right rate, but its {word} was worked out on an old amount. "
                    f"Working it out again moves it by {_m(rest)}, which {_raises(eff)}.")
            else:
                add(n, "knock_on", eff, f"{name(n)} following the other changes",
                    f"{name(n)} depends on the values above. The amount its rate is applied to changed, so its {word} {grew} by "
                    f"{_m(rest)} even without touching its rate. That {_raises(eff)}.")
    if not ctx.nodes_of(TAX) and ca["tax"] != cb["tax"]:
        eff = (ca["tax"] - cb["tax"]) * fx0
        add("REF", "knock_on", eff, "the tax following the other changes",
            f"The case has no tax event, so tax is worked out at the contract rate ({pct(ctx.reference.tax_rate)}). "
            f"The taxed amount changed, which {_raises(eff)}.")

    # currency, adjustments, rounding
    fx1 = ca["fx_rate"]
    if fx0 != fx1:
        n = ctx.nodes_of(CURRENCY)[0]
        eff = (fx1 - fx0) * (ca["gross"] - ca["discount"] + ca["tax"])
        note = _policy_note(fx0, fx1, D(allowed[n]["fx_rate"]), fmt_plain) if n in allowed else ""
        add(n, "edited", eff, f"the FX rate on {name(n)}",
            f"{who} the FX rate on {name(n)} from {fmt_plain(fx0)} to {fmt_plain(fx1)}. Every unit of the invoice is "
            f"multiplied by it, so this {_raises(eff)}.{note}")
    for n in ctx.nodes_of(ADJUSTMENT):
        v0, v1 = D(b[n]["amount"]), D(a[n]["amount"])
        if v0 != v1 and "·" in n:
            add(n, "edited", v1 - v0, f"the invoice total typed on {name(n)}",
                f"You typed the invoice total on {name(n)} yourself. The other values explain "
                f"{ca['net'] - (v1 - v0):,.2f}, so the remaining {_m(v1 - v0)} is a manual difference that "
                f"{'raises' if v1 > v0 else 'lowers'} the total and that no other value explains.")
        elif v0 != v1:
            note = _policy_note(v0, v1, D(allowed[n]["amount"]), lambda x: f"{D(x):,.2f}") if n in allowed else ""
            add(n, "edited", v1 - v0, f"the adjustment on {name(n)}",
                f"{who} the fixed amount on {name(n)} from {v0:,.2f} to {v1:,.2f}. It is added straight to the total, "
                f"so this {_raises(v1 - v0)}.{note}")
    r = ctx.nodes_of(ROUNDING)
    d_round = ca["rounding_adj"] - cb["rounding_adj"]
    rule_moved = bool(r) and any(str(b[r[0]].get(f)) != str(a[r[0]].get(f)) for f in ("decimals", "mode"))
    if d_round or rule_moved:
        node = r[0] if r else "REF"
        if rule_moved:
            rule = lambda s: f"{s['decimals']} decimals, {s['mode']}"  # noqa: E731
            text = f"{who} the rounding rule on {name(node)} from {rule(b[node])} to {rule(a[node])}. "
        else:
            text = "The amount being rounded changed, so the rounding difference changed with it. "
        add(node, "edited" if rule_moved else "knock_on", d_round, "rounding",
            text + (f"That {_raises(d_round)}." if d_round else "The total does not move."))

    move = ca["net"] - cb["net"]
    for c in causes:
        c["critical"] = False
        c["tiny"] = c["kind"] != "edited" and abs(c["effect"]) < _CENT  # a rounding wobble: kept so the parts add up, not shown
    main = max(causes, key=lambda c: abs(c["effect"]), default=None)
    if main and main["effect"]:
        main["critical"] = True

    if not causes:
        headline = "Nothing moved: every value is the same as recorded."
    elif abs(move) < _CENT:
        headline = "The invoice total ends where it started: the changes cancel out or are too small to see."
    else:
        headline = (f"The invoice total {'went up' if move > 0 else 'went down'} by {_m(move)}, "
                    f"from {cb['net']:,.2f} to {ca['net']:,.2f}.")
    critical = None
    if main and main["effect"]:
        against = [c for c in causes if c["effect"] * main["effect"] < 0 and abs(c["effect"]) >= abs(main["effect"]) / 100]
        critical = f"The change that mattered most is {main['short']}: it {_raises(main['effect'])}."
        if against:
            critical += f" Other changes pulled the other way by {_m(sum(c['effect'] for c in against))}."

    d_loss = loss_after - loss_before
    kind, gap = ctx.reference.loss.kind, compliant - ca["net"]
    where = (f"The compliant total is {compliant:,.2f} and does not move. The invoice is now "
             + ("exactly on it" if abs(gap) < _CENT else f"{_m(gap)} {'below' if gap > 0 else 'above'} it"))
    if kind == "threshold":
        rule = (f". This contract counts a fixed loss of {ctx.reference.loss.amount:,.2f} whenever the gap is more than "
                f"{ctx.reference.loss.tolerance:,.2f}")
    elif kind == "shortfall" and gap < -_CENT:
        rule = ". Only billing too little counts as a loss here, so the loss is zero, but the customer is billed more than agreed"
    else:
        rule = ""
    moved = (f"the loss stays at {loss_after:,.2f}" if abs(d_loss) < _CENT else
             f"the loss {'grows' if d_loss > 0 else 'shrinks'} by {_m(d_loss)}, from {loss_before:,.2f} to {loss_after:,.2f}")
    result = f"{where}{rule}. So {moved}{'' if abs(d_loss) < _CENT else ', which is worse' if d_loss > 0 else ', but only because the customer is over-billed' if kind == 'shortfall' and gap < -_CENT else ', which is better'}."
    order = {"edited": 0, "order": 1, "knock_on": 2}
    causes.sort(key=lambda c: order[c["kind"]])
    return {"headline": headline, "critical": critical, "result": result, "move": str(move), "loss_move": str(d_loss),
            "causes": [{**c, "effect": str(c["effect"])} for c in causes]}
