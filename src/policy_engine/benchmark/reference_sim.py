"""
reference_sim.py
----------------
Member 2 -- the benchmark's REFERENCE SIMULATOR and ground-truth oracle.

    *** This is NOT the replay operator R_P(X,S). ***
    R_P is Member 1's deliverable (replay_core). This module is a deliberately
    separate, from-scratch re-implementation of the frozen-domain arithmetic
    that the benchmark generator uses to compute HIDDEN ground truth
    (coalition values, Shapley shares, validity label). It imports nothing
    from policy_engine.domain / corrections, so that

        system output  ==  benchmark truth

    is evidence of two independent implementations agreeing, not one
    implementation agreeing with itself. tests/test_benchmark.py cross-checks
    the two on every generated case.

It works on plain dicts (`base`, `events`) built by the generator, never on
the system's CaseModel.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from itertools import combinations, permutations
from math import factorial, lcm
from typing import Iterable, Mapping, Sequence

_MODES = {"ROUND_HALF_UP": ROUND_HALF_UP, "ROUND_HALF_EVEN": ROUND_HALF_EVEN, "ROUND_DOWN": ROUND_DOWN}
_RANK = {"price": 0, "qty": 0, "discount": 1, "tax": 2, "currency": 3, "adjustment": 4, "rounding": 5}
ACTIVE_KINDS = frozenset(_RANK)


def _q(x: Decimal, dp: int, mode: str) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-dp), rounding=_MODES[mode])


class _Ledger:
    """raw input fields + stored (posted) derived amounts, per active event."""

    def __init__(self, base: Mapping, events: Mapping[str, Mapping], fields: Mapping[str, Mapping]):
        self.base = base
        self.kind = {i: e["kind"] for i, e in events.items() if e["kind"] in ACTIVE_KINDS}
        self.slot = {i: e.get("slot") or 0 for i, e in events.items() if e["kind"] == "discount"}
        self.raw = {i: dict(fields[i]) for i in self.kind}
        self.amt: dict[str, Decimal] = {}  # discount/tax stored amounts
        self.adj: Decimal | None = None  # rounding stored adj
        self.has = set(self.kind.values())

    # -- accessors
    def ids(self, kind: str) -> list[str]:
        return sorted((i for i, k in self.kind.items() if k == kind), key=lambda i: (self.slot.get(i, 0), i))

    def gross(self) -> Decimal:
        p = self.raw[self.ids("price")[0]]["unit_price"] if "price" in self.has else self.base["price"]
        q = self.raw[self.ids("qty")[0]]["quantity"] if "qty" in self.has else self.base["qty"]
        return p * q

    def disc_total(self) -> Decimal:
        return sum((self.amt[i] for i in self.ids("discount")), Decimal(0))

    def tax(self) -> Decimal:
        if "tax" in self.has:
            return self.amt[self.ids("tax")[0]]
        return self.base["tax_rate"] * (self.gross() - self.disc_total())

    def fx(self) -> Decimal:
        return self.raw[self.ids("currency")[0]]["fx_rate"] if "currency" in self.has else self.base["fx"]

    def adj_total(self) -> Decimal:
        return sum((self.raw[i]["amount"] for i in self.ids("adjustment")), Decimal(0))

    def pre(self) -> Decimal:
        return (self.gross() - self.disc_total() + self.tax()) * self.fx() + self.adj_total()

    def net(self) -> Decimal:
        pre = self.pre()
        if "rounding" in self.has:
            return pre + self.adj
        return _q(pre, self.base["dp"], self.base["mode"])

    # -- (re)derive ONE node's stored amount from current state
    def derive(self, nid: str) -> None:
        k = self.kind[nid]
        if k == "discount":
            base_amt = self.gross()
            if self.base["stacking"] == "multiplicative":
                for j in self.ids("discount"):
                    if self.slot[j] < self.slot[nid]:
                        base_amt -= self.amt[j]
            self.amt[nid] = self.raw[nid]["rate"] * base_amt
        elif k == "tax":
            self.amt[nid] = self.raw[nid]["rate"] * (self.gross() - self.disc_total())
        elif k == "rounding":
            pre = self.pre()
            self.adj = _q(pre, self.raw[nid]["decimals"], self.raw[nid]["mode"]) - pre

    def post_all(self) -> None:
        """Consistent posting from the raw fields, stage by stage."""
        for nid in sorted(self.kind, key=lambda i: (_RANK[self.kind[i]], self.slot.get(i, 0), i)):
            self.derive(nid)


def _observed_fields(events: Mapping[str, Mapping]) -> dict[str, dict]:
    return {i: dict(e["observed"]) for i, e in events.items() if e["kind"] in ACTIVE_KINDS}


def simulate(base: Mapping, events: Mapping[str, Mapping], order: Sequence[str]) -> Decimal:
    """Net after correcting exactly `order` (left to right) starting from the
    observed, consistently posted ledger."""
    fields = _observed_fields(events)
    led = _Ledger(base, events, fields)
    led.post_all()
    for nid in order:
        e = events[nid]
        if e["kind"] not in ACTIVE_KINDS or e.get("exempt"):
            continue
        led.raw[nid].update(e["compliant"])
        led.derive(nid)
    return led.net()


def compliant_net(base: Mapping, events: Mapping[str, Mapping]) -> Decimal:
    fields = {
        i: dict(e["observed"] if e.get("exempt") else e["compliant"])
        for i, e in events.items() if e["kind"] in ACTIVE_KINDS
    }
    led = _Ledger(base, events, fields)
    led.post_all()
    return led.net()


def loss_of(spec: Mapping, net: Decimal, n_star: Decimal) -> Decimal:
    dev = n_star - net
    if spec["kind"] == "shortfall":
        return max(Decimal(0), dev)
    if spec["kind"] == "absolute":
        return abs(dev)
    return spec["amount"] if abs(dev) > spec["tolerance"] else Decimal(0)


# ---- policy precedence, re-derived independently from the policy JSON ---------
_CID_KIND = {
    "price_correction": "price", "quantity_correction": "qty", "discount_correction": "discount",
    "tax_correction": "tax", "currency_correction": "currency",
    "adjustment_correction": "adjustment", "rounding_correction": "rounding",
}


def policy_kind_precedence(policy_dict: Mapping) -> tuple[set[tuple[str, str]], bool]:
    """(transitive closure of 'kind a before kind b', within-type slot rule present)."""
    edges = {
        (_CID_KIND[r["before"]], _CID_KIND[r["after"]])
        for r in policy_dict.get("canonical_orderings", []) if "before" in r
    }
    within = any("within" in r for r in policy_dict.get("canonical_orderings", []))
    kinds = {k for e in edges for k in e}
    for m in kinds:
        for a in kinds:
            for b in kinds:
                if (a, m) in edges and (m, b) in edges:
                    edges.add((a, b))
    return edges, within


def _policy_pairs(active: Sequence[str], events: Mapping, prec: set, within: bool) -> set[tuple[str, str]]:
    out = set()
    for a, b in permutations(active, 2):
        ka, kb = events[a]["kind"], events[b]["kind"]
        if ka == kb:
            if within and ka == "discount" and events[a]["slot"] < events[b]["slot"]:
                out.add((a, b))
        elif (ka, kb) in prec:
            out.add((a, b))
    return out


def _closure(pairs: Iterable[tuple[str, str]]) -> set[tuple[str, str]]:
    cl = set(pairs)
    changed = True
    while changed:
        changed = False
        for (a, b) in list(cl):
            for (c, d) in list(cl):
                if b == c and (a, d) not in cl:
                    cl.add((a, d))
                    changed = True
    return cl


def _legit(nodes: Sequence[str], structural: set[tuple[str, str]]) -> list[tuple[str, ...]]:
    out = []
    for perm in permutations(nodes):
        pos = {n: i for i, n in enumerate(perm)}
        if all(pos[a] < pos[b] for (a, b) in structural if a in pos and b in pos):
            out.append(perm)
    return out


def shapley_exact(players: Sequence[str], v: Mapping[frozenset, Fraction]) -> dict[str, Fraction]:
    n = len(players)
    phi: dict[str, Fraction] = {}
    for i in players:
        rest = [p for p in players if p != i]
        total = Fraction(0)
        for r in range(len(rest) + 1):
            w = Fraction(factorial(r) * factorial(n - r - 1), factorial(n))
            for S in combinations(rest, r):
                s = frozenset(S)
                total += w * (v[s | {i}] - v[s])
        phi[i] = total
    return phi


MAX_BRUTE_FORCE = 7  # above this, trying every order of every subset is no longer possible (16 events: 16! orders)


def _compute_truth_large(base, events, loss_spec, active, all_ids, structural, pol, n_star, l0, core_cap=MAX_BRUTE_FORCE) -> dict:
    """compute_truth for a case with many manual adjustments. Every order of the OTHER events (the core) is still tried;
    an adjustment is then a plain amount on top, by this argument:

      * the net is (gross - discounts + tax) x fx + adjustments, rounded to the cent (stored or fresh rounding);
      * correcting an adjustment moves the pre-rounding total by d, whatever has been corrected before it;
      * d is a whole number of cents and the total stays positive, so rounding(x + d) = rounding(x) + d for half-up.

    So correcting it moves the net by exactly d in every order: it never changes a verdict, and net(S) = net(core of S)
    + the d's in S. The conditions are checked here; a case that breaks one raises OracleTooLarge and is drawn again."""
    amounts = {i: events[i]["compliant"]["amount"] - events[i]["observed"]["amount"]
               for i in active if events[i]["kind"] == "adjustment" and not events[i].get("exempt")}
    core = [i for i in active if i not in amounts]
    cent = Decimal(1).scaleb(-base["dp"])
    if len(core) > core_cap:
        raise OracleTooLarge(f"{len(core)} events besides the adjustments; every order of at most {core_cap} can be tried")
    if base["mode"] != "ROUND_HALF_UP" or any(d <= 0 or d % cent for d in amounts.values()):
        raise OracleTooLarge("an adjustment is not a positive number of whole cents")
    combined = _closure(structural | pol)
    if any((a, a) in combined for a in active):
        raise OracleTooLarge("the log and the policy order contradict each other through an adjustment")

    core_net, core_verdict = {}, {}
    for r in range(len(core) + 1):
        for S in combinations(core, r):
            nets = {}
            for o in _legit(S, structural):
                led = _Ledger(base, events, _observed_fields(events))
                led.post_all()
                for nid in o:
                    if not events[nid].get("exempt"):
                        led.raw[nid].update(events[nid]["compliant"])
                        led.derive(nid)
                if led.pre() <= 0 or led.net() <= 0:
                    raise OracleTooLarge("the total is not positive")
                nets[o] = led.net()
            verdict, net = "PASS", next(iter(nets.values()))
            if len(set(nets.values())) > 1:
                agreed = {n for o, n in nets.items() if all(o.index(a) < o.index(b) for a, b in pol if a in o and b in o)}
                if len(agreed) != 1:
                    raise OracleTooLarge("the policy does not settle every order (large cases must be policy-ordered)")
                verdict, net = "POLICY_ORDERED", agreed.pop()
            core_net[frozenset(S)], core_verdict[frozenset(S)] = net, verdict

    values, verdicts = {}, {}
    for r in range(len(active) + 1):
        for S in combinations(active, r):
            part = frozenset(i for i in S if i not in amounts)
            net = core_net[part] + sum((amounts[i] for i in S if i in amounts), Decimal(0))
            values[S] = Fraction(l0 - loss_of(loss_spec, net, n_star))
            verdicts[S] = core_verdict[part]
    phi = _shapley_whole_numbers(active, values)
    assert sum(phi.values()) == values[tuple(active)] - values[()]
    return {
        "candidate_event_ids": all_ids, "active_event_ids": active, "realized_loss": l0, "compliant_net": n_star,
        "classification": "POLICY_ORDERED" if "POLICY_ORDERED" in verdicts.values() else "PASS",
        "subset_verdicts": verdicts, "coalition_values": values, "shapley": phi,
    }


def _shapley_whole_numbers(players: Sequence[str], v: Mapping[tuple, Fraction]) -> dict[str, Fraction]:
    """shapley_exact in another form, quick enough for 16 players: a subset S of size s enters player i's share with
    weight +(s-1)!(n-s)!/n! when i is in S and -s!(n-s-1)!/n! when it is not."""
    n, scale = len(players), lcm(*(x.denominator for x in v.values()))
    total = dict.fromkeys(players, 0)
    for S, x in v.items():
        s, whole = len(S), x.numerator * (scale // x.denominator)
        inside = factorial(s - 1) * factorial(n - s) * whole if s else 0
        outside = factorial(s) * factorial(n - s - 1) * whole if s < n else 0
        for i in players:
            total[i] += inside if i in S else -outside
    return {i: Fraction(t, factorial(n) * scale) for i, t in total.items()}


def compute_truth(
    base: Mapping,
    events: Mapping[str, Mapping],
    loss_spec: Mapping,
    policy_dict: Mapping,
    structural_pairs: Iterable[tuple[str, str]],
) -> dict:
    """Hidden ground truth for one case.

    Verdict definition (outcome-based):
      * legitimate orders = permutations of S consistent with the structural
        locks. If every legitimate order yields the same NET -> PASS for S.
      * else restrict to legitimate orders that also respect every policy
        precedence not contradicted by a structural lock. If all of THOSE
        agree -> POLICY_ORDERED for S (value = that common net).
      * else -> BLOCKED for S (no defensible value).
    Case verdict = worst subset verdict. Shapley is defined only when no
    subset is BLOCKED.
    """
    active = sorted(i for i, e in events.items() if e["kind"] in ACTIVE_KINDS)
    all_ids = sorted(events)
    structural = _closure({(a, b) for (a, b) in structural_pairs if a in active and b in active})
    prec, within = policy_kind_precedence(policy_dict)
    pol = {(a, b) for (a, b) in _policy_pairs(active, events, prec, within) if (b, a) not in structural}

    n_star = compliant_net(base, events)
    l0 = loss_of(loss_spec, simulate(base, events, []), n_star)
    if len(active) > MAX_BRUTE_FORCE:
        return _compute_truth_large(base, events, loss_spec, active, all_ids, structural, pol, n_star, l0)

    values: dict[frozenset, Fraction | None] = {}
    verdicts: dict[frozenset, str] = {}
    for r in range(len(active) + 1):
        for S in combinations(active, r):
            legit = _legit(S, structural)
            nets = {o: simulate(base, events, o) for o in legit}
            if len(set(nets.values())) <= 1:
                verdict, net = "PASS", next(iter(nets.values()))
            else:
                consistent = [o for o in legit if all(o.index(a) < o.index(b) for (a, b) in pol if a in o and b in o)]
                cn = {nets[o] for o in consistent}
                if consistent and len(cn) == 1:
                    verdict, net = "POLICY_ORDERED", next(iter(cn))
                else:
                    verdict, net = "BLOCKED", None
            verdicts[frozenset(S)] = verdict
            values[frozenset(S)] = None if net is None else Fraction(l0 - loss_of(loss_spec, net, n_star))

    rank = {"PASS": 0, "POLICY_ORDERED": 1, "BLOCKED": 2}
    case_verdict = max(verdicts.values(), key=rank.__getitem__)
    phi = None
    if case_verdict != "BLOCKED":
        phi = shapley_exact(active, values)  # type: ignore[arg-type]
        assert sum(phi.values()) == values[frozenset(active)]  # efficiency, exact in Fraction

    return {
        "candidate_event_ids": all_ids,
        "active_event_ids": active,
        "realized_loss": l0,
        "compliant_net": n_star,
        "classification": case_verdict,
        "subset_verdicts": {tuple(sorted(s)): v for s, v in verdicts.items()},
        "coalition_values": {tuple(sorted(s)): v for s, v in values.items()},
        "shapley": phi,
    }


# =============================================================================================
# Corrected-ledger truth (benchmark v2). Independent of replay_core, like everything above.
#
# "Corrected ledger" C: every NON-EXEMPT node's INPUT is restored to its compliant value, but the
# stored (posted) amounts of discount / tax / rounding nodes stay as originally posted (stale).
# Only the stale amounts can make the books wrong once the inputs are right, and only the order in
# which posted-amount nodes are re-derived can change the outcome.
# =============================================================================================
POSTED_KINDS = frozenset({"discount", "tax", "rounding"})
INPUT_KINDS = frozenset({"price", "qty", "currency", "adjustment"})
MAX_POSTED_NODES = 7  # soft cap on discount / tax / rounding nodes; ledger_truth is exponential in them
RESOLUTION_CLASSES = ("SWAP_ONLY", "MULTI_EDIT_ONLY", "BOTH", "DIRECT_FIX")


class OracleTooLarge(RuntimeError):
    pass


def _corrected_ledger(base, events) -> _Ledger:
    led = _Ledger(base, events, _observed_fields(events))
    led.post_all()  # as originally posted
    for nid, e in events.items():
        if e["kind"] in ACTIVE_KINDS and not e.get("exempt"):
            led.raw[nid].update(e["compliant"])  # inputs corrected, posted amounts untouched
    return led


def _simulate_from_corrected(base, events, order) -> Decimal:
    led = _corrected_ledger(base, events)
    for nid in order:
        e = events[nid]
        if e["kind"] in ACTIVE_KINDS and not e.get("exempt"):
            led.derive(nid)
    return led.net()


def ledger_truth(base, events, loss_spec, policy_dict, structural_pairs_all) -> dict:
    """structural_pairs_all: (before, after) log locks over ALL events (contexts included); they are closed
    transitively BEFORE being restricted to the posted nodes, so a lock through a context event still holds."""
    active = sorted(i for i, e in events.items() if e["kind"] in ACTIVE_KINDS)
    posted = [i for i in active if events[i]["kind"] in POSTED_KINDS and not events[i].get("exempt")]
    if len(posted) > MAX_POSTED_NODES:
        raise OracleTooLarge(f"{len(posted)} posted nodes exceed the oracle cap of {MAX_POSTED_NODES}")
    locks = _closure(set(structural_pairs_all))
    n_star = compliant_net(base, events)
    n_obs = simulate(base, events, [])
    led_c = _corrected_ledger(base, events)
    n_c = led_c.net()
    l_obs = loss_of(loss_spec, n_obs, n_star)
    l_c = loss_of(loss_spec, n_c, n_star)
    prec, within = policy_kind_precedence(policy_dict)
    pol_all = _policy_pairs(posted, events, prec, within)

    def locked(a, b):
        return (a, b) in locks or (b, a) in locks

    # swappable pairs: posted-amount nodes, not log-locked, whose two orders give different totals
    pairs = []
    for i, a in enumerate(posted):
        for b in posted[i + 1:]:
            if locked(a, b):
                continue
            n_ab = _simulate_from_corrected(base, events, [a, b])
            n_ba = _simulate_from_corrected(base, events, [b, a])
            if n_ab == n_ba:
                continue
            first = (a, b) if (a, b) in pol_all else (b, a) if (b, a) in pol_all else None
            pairs.append({"pair": [a, b], "blocked": first is None,
                          "authoritative_order": list(first) if first else None,
                          "net_ab": n_ab, "net_ba": n_ba})

    # verdict over every subset of the posted nodes, starting from the corrected ledger
    counts = {"PASS": 0, "POLICY_ORDERED": 0, "BLOCKED": 0}
    for r in range(len(posted) + 1):
        for S in combinations(posted, r):
            legit = _legit(S, locks)
            nets = {o: _simulate_from_corrected(base, events, o) for o in legit}
            if len(set(nets.values())) <= 1:
                counts["PASS"] += 1
                continue
            pol = {(a, b) for (a, b) in pol_all if (b, a) not in locks}
            ok = [o for o in legit if all(o.index(a) < o.index(b) for (a, b) in pol if a in o and b in o)]
            counts["POLICY_ORDERED" if ok and len({nets[o] for o in ok}) == 1 else "BLOCKED"] += 1

    has_input = any(events[i]["kind"] in INPUT_KINDS and not events[i].get("exempt")
                    and events[i]["observed"] != events[i]["compliant"] for i in active)
    has_swap = bool(pairs)
    if has_swap and has_input:
        cls = "BOTH"
    elif has_swap:
        cls = "SWAP_ONLY"
    elif not has_input and posted:
        cls = "DIRECT_FIX"
    else:
        cls = "MULTI_EDIT_ONLY"
    return {
        "resolution_class": cls,
        "blocked": any(p["blocked"] for p in pairs) or counts["BLOCKED"] > 0,
        "posted_nodes": posted,
        "swappable_pairs": pairs,
        "policy_summary": counts,
        "observed_net": n_obs, "corrected_inputs_net": n_c, "compliant_net": n_star,
        "loss_observed": l_obs,
        "loss_from_stale_amounts": l_c,              # what only re-deriving posted amounts can remove
        "loss_from_inputs": l_obs - l_c,             # what correcting price / qty / FX / adjustments removes
    }
