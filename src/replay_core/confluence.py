"""
confluence.py
-------------
Member 1 -- the composition-consistency (confluence) checker (roadmap Month 4, the
critical milestone). It decides, for every subset S of the candidate events,
whether correcting S yields ONE well-defined financial outcome, and classifies

    PASS            every legitimate application order gives the same net
    POLICY_ORDERED  orders disagree, but the policy fixes an authoritative order
    BLOCKED         orders disagree and the policy does not resolve it
                    -> no defensible number; attribution must be withheld

Division of labour
------------------
    this module (Member 1)  WHETHER orders disagree, and WHICH pairs.
    policy_engine.ordering.resolve_order (Member 2)  WHETHER THE POLICY RESOLVES it.
    policy_engine.loss.coalition_value               v(S) on the chosen order.

What "legitimate order" means
-----------------------------
A permutation of S that respects every STRUCTURAL lock (the log fixed that order;
`given_constraints` from constraint_extraction). Structural locks are closed
transitively (a<c and c<b lock a<b even if c is not in S). Only PAIRS WITH NO LOCK
are ever swapped -- those are the permutable pairs. Structure narrows the search;
it does not decide the answer: a structurally permutable pair can still disagree
(its correction arithmetic does not commute) -- that is exactly what is tested.

Events whose correction is the identity (context events, approved exceptions) cannot
change any outcome, so they are dropped from the order search -- but exempt events
remain PLAYERS (value 0) in the subset enumeration, as in the benchmark truth.

How the search works (exact, not sampled)
-----------------------------------------
Brute-forcing all |S|! permutations is ~110k replays for 8 events. Instead we walk the
lattice of "order ideals" (sets of already-applied events that respect the locks) and
keep the set of DISTINCT STATES reached at each ideal, not the set of orders.
    * S agrees  <=>  all distinct final states have the same net.
    * pair (a,b) is order-sensitive  <=>  at some reachable (ideal, state) where both
      are applicable, applying a;b vs b;a leads to states that some common suffix
      carries to different final nets  (memoised `_differ`).
This is exactly the definition of `policy_engine.ordering.probe_subset` (adjacent
swap of an unlocked pair changes the final net) -- the test-suite asserts the two
agree on every subset of every benchmark case -- at a small fraction of the cost.

More than 10 correctable events
-------------------------------
The search is exponential, so above MAX_PLAYERS the events are first split into groups that cannot affect each
other (`independent_groups`). Each group is searched exactly as above and the results are added together, which gives
the same verdict, pairs and v(S) for every subset as one big search would (the test-suite checks this on every
benchmark case and on random cases). If one group alone is above MAX_PLAYERS, or the case is above
MAX_TOTAL_PLAYERS, the check is refused with a message; nothing is ever sampled or estimated.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from itertools import combinations
from typing import Any, Iterable, Mapping, Sequence

from policy_engine import CaseState, apply_correction, compute_net
from policy_engine.domain import CURRENCY, DISCOUNT, GROSS_PRICE, GROSS_QTY, ROUNDING, TAX, pre_rounding
from policy_engine.loss import compliant_net, loss_of_deviation
from policy_engine.ordering import (
    BLOCKED, PASS, POLICY_ORDERED, OrderResolution, classify_case, resolve_order,
)
from policy_engine.schema import CasePolicy, Policy

from replay_core.replay import ReplayOperator, subset_key


class ConfluenceTooLarge(RuntimeError):
    """Too many events affect each other for the exact search (8 free events take ~2 s, 10 take ~20 s), or the case is
    too large overall. Refuse with a clear message instead of hanging."""


class ConfluenceInvariantError(RuntimeError):
    """An internal consistency check failed (a bug, never a data problem)."""


def _state_key(state: CaseState) -> tuple:
    """Hashable, value-equal identity of a state (Decimal hash/eq are value-based).
    Relies on stable dict order (corrections update fields in place); if two equal states ever
    got different keys the only effect would be lost sharing, never a wrong verdict, because
    final outcomes are compared by net, not by key."""
    return tuple((n, tuple(a.items())) for n, a in state.nodes.items())


def transitive_closure(pairs: Iterable[tuple[str, str]]) -> set[tuple[str, str]]:
    cl = {(a, b) for a, b in pairs}
    changed = True
    while changed:
        changed = False
        for (a, b) in list(cl):
            for (c, d) in list(cl):
                if b == c and a != d and (a, d) not in cl:
                    cl.add((a, d))
                    changed = True
    return cl


# --------------------------------------------------------------------------- results
@dataclass(frozen=True, slots=True)  # slots: a 16-event case holds 65,536 of these
class SubsetVerdict:
    subset: tuple[str, ...]  # sorted
    verdict: str  # PASS | POLICY_ORDERED | BLOCKED
    agree: bool  # do all legitimate orders give one net?
    effective: tuple[str, ...]  # members whose correction is not the identity
    unlocked_pairs: int  # pairs actually tested (no structural lock)
    locked_pairs: int  # pairs skipped because the log fixed their order
    disagreeing_pairs: tuple[tuple[str, str], ...]
    nets: tuple[Decimal, ...]  # distinct outcomes over legitimate orders, before `shift` is added
    order_used: tuple[str, ...] | None  # order replayed for v(S); None if BLOCKED
    value: Decimal | None  # v(S); None if BLOCKED
    resolution: OrderResolution | None  # set when the orders disagreed
    shift: Decimal = Decimal(0)  # split cases: what the events that stand alone add to every outcome

    @property
    def key(self) -> str:
        return subset_key(self.subset)

    @property
    def distinct_nets(self) -> tuple[Decimal, ...]:
        """The different totals the legitimate orders reach."""
        if not self.shift:
            return self.nets
        with localcontext() as dec:
            dec.prec = 80
            return tuple(n + self.shift for n in self.nets)

    @property
    def blocked(self) -> bool:
        return self.verdict == BLOCKED

    def to_dict(self) -> dict[str, Any]:
        r = self.resolution
        return {
            "key": self.key, "subset": list(self.subset), "verdict": self.verdict, "agree": self.agree,
            "effective": list(self.effective),
            "unlocked_pairs": self.unlocked_pairs, "locked_pairs": self.locked_pairs,
            "disagreeing_pairs": [list(p) for p in self.disagreeing_pairs],
            "distinct_nets": [str(n) for n in self.distinct_nets],
            "order_used": list(self.order_used) if self.order_used is not None else None,
            "value": str(self.value) if self.value is not None else None,
            "policy": None if r is None else {
                "status": r.status, "reason_code": r.reason_code,
                "applied_rules": list(r.applied_rules),
                "overridden_rules": list(r.overridden_rules),
                "unresolved_pairs": [list(p) for p in r.unresolved_pairs],
                "unresolved_fields": list(r.unresolved_fields),
            },
        }


@dataclass(frozen=True)
class CaseVerdict:
    classification: str  # worst subset verdict
    players: tuple[str, ...]
    subsets: Mapping[str, SubsetVerdict]  # key -> verdict, every subset of the players
    stats: Mapping[str, int]
    groups: tuple[tuple[str, ...], ...] = ()  # events that affect each other, directly or through another event
    split: bool = False  # were the groups checked separately (more than MAX_PLAYERS events)?

    @property
    def blocked_subsets(self) -> tuple[SubsetVerdict, ...]:
        return tuple(v for v in self.subsets.values() if v.blocked)

    @property
    def attribution_allowed(self) -> bool:
        """Attribution is only defensible when no subset is BLOCKED."""
        return self.classification != BLOCKED

    def coalition_values(self) -> dict[str, Decimal | None]:
        """key -> v(S), None for BLOCKED subsets (benchmark/evaluate.py format, before str())."""
        return {k: v.value for k, v in self.subsets.items()}

    def prediction(self, shapley: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """The dict `policy_engine.benchmark.evaluate.score_case` expects. `shapley` comes from
        the attribution layer (Member 3); it is forced to None when attribution is not allowed."""
        return {
            "classification": self.classification,
            "coalition_values": {k: (None if v is None else str(v)) for k, v in self.coalition_values().items()},
            "shapley": ({k: str(v) for k, v in shapley.items()} if (shapley and self.attribution_allowed) else None),
        }

    def to_dict(self, include_subsets: bool = True) -> dict[str, Any]:
        worst = [v.to_dict() for v in self.blocked_subsets]
        d: dict[str, Any] = {
            "classification": self.classification, "attribution_allowed": self.attribution_allowed,
            "players": list(self.players), "stats": dict(self.stats),
            "counts": {c: sum(1 for v in self.subsets.values() if v.verdict == c)
                       for c in (PASS, POLICY_ORDERED, BLOCKED)},
            "blocked_subsets": worst[:20],
        }
        if include_subsets:
            d["subsets"] = [v.to_dict() for v in self.subsets.values()]
        return d


# --------------------------------------------------------------------------- the checker
class ConfluenceChecker:
    """Order-invariance testing + verdict classification for ONE case."""

    def __init__(
        self,
        operator: ReplayOperator,
        policy: CasePolicy | Policy,
        structural_pairs: Iterable[tuple[str, str]] | None = None,
        permutable_pairs: Iterable[tuple[str, str]] | None = None,
    ):
        self.op = operator
        self.ctx = operator.ctx
        self.model = operator.model
        self.policy = policy
        if structural_pairs is None:
            structural_pairs = policy.structural_pairs() if isinstance(policy, CasePolicy) else []
        self.locks: set[tuple[str, str]] = transitive_closure(structural_pairs)
        self._permutable = (
            {frozenset(p) for p in permutable_pairs} if permutable_pairs is not None else None
        )
        self.players: tuple[str, ...] = tuple(self.ctx.active_nodes())
        self._rank = {n: i for i, n in enumerate(self.ctx.stage_sorted(self.ctx.node_types))}
        self._cache: dict[frozenset, SubsetVerdict] = {}
        # A state depends only on the sequence of corrections applied to X, so a transition
        # (state, node) -> state is the same in every subset's search: share them all.
        self._trans: dict[tuple, tuple[tuple, CaseState]] = {}
        self._obs_key = _state_key(operator.observed)
        # states reachable at an ideal depend only on the events INSIDE it (locks among them),
        # so a layer is shared by every subset that contains the ideal.
        self._layers: dict[frozenset, dict[tuple, CaseState]] = {}
        self._nets: dict[tuple, Decimal] = {}
        # set only for a case with more than MAX_PLAYERS events: see independent_groups()
        self._groups: tuple[tuple[str, ...], ...] | None = None
        self._group_search: dict[tuple[str, ...], tuple] = {}
        self._group_delta: dict[tuple[str, ...], Decimal] = {}
        self._group_union: dict[tuple[tuple[str, ...], ...], tuple] = {}
        self._target: Decimal | None = None
        self.stats = {"corrections_applied": 0, "states_explored": 0, "subsets_checked": 0}

    # ---- construction from a loaded benchmark case --------------------------------
    @classmethod
    def from_loaded(cls, loaded) -> "ConfluenceChecker":
        permutable = [(p.event_id_a, p.event_id_b) for p in loaded.constraints.permutable_pairs]
        return cls(loaded.operator(), loaded.policy, permutable_pairs=permutable)

    # ---- internals --------------------------------------------------------------
    def _step(self, key: tuple, state: CaseState, node: str) -> tuple[tuple, CaseState]:
        """Apply one correction, memoised on (state, node). Returns (new key, new state)."""
        hit = self._trans.get((key, node))
        if hit is not None:
            return hit
        self.stats["corrections_applied"] += 1
        nxt = apply_correction(state, node, self.ctx)
        out = (_state_key(nxt), nxt)
        self._trans[(key, node)] = out
        return out

    def _net(self, key: tuple, state: CaseState) -> Decimal:
        n = self._nets.get(key)
        if n is None:
            n = self._nets[key] = compute_net(state, self.ctx)
        return n

    def _layer(self, ideal: frozenset) -> dict[tuple, CaseState]:
        """Distinct states reachable by applying exactly the events of `ideal`, in every order
        consistent with the locks. Built from the layers of (ideal minus one maximal event)."""
        hit = self._layers.get(ideal)
        if hit is not None:
            return hit
        if not ideal:
            out = {self._obs_key: self.op.observed}
        else:
            locks = self._locks_among(ideal)
            out = {}
            for c in sorted(ideal):
                if any(a == c for (a, _b) in locks):  # c has a successor inside the ideal: not last
                    continue
                for k, st in self._layer(ideal - {c}).items():
                    k2, s2 = self._step(k, st, c)
                    out.setdefault(k2, s2)
        self._layers[ideal] = out
        self.stats["states_explored"] += len(out)
        return out

    def _locks_among(self, nodes: Iterable[str]) -> set[tuple[str, str]]:
        s = set(nodes)
        return {(a, b) for (a, b) in self.locks if a in s and b in s}

    def _canonical_legit_order(self, nodes: Sequence[str]) -> tuple[str, ...]:
        """A deterministic order consistent with the locks: stage order wherever free."""
        locks = self._locks_among(nodes)
        remaining, out = set(nodes), []
        while remaining:
            ready = [n for n in remaining if not any((m, n) in locks for m in remaining if m != n)]
            if not ready:
                raise ConfluenceInvariantError(f"structural locks form a cycle among {sorted(remaining)}")
            nxt = min(ready, key=lambda n: self._rank[n])
            out.append(nxt)
            remaining.remove(nxt)
        return tuple(out)

    def _search(self, effective: Sequence[str]):
        """Walk the ideal lattice. Returns (distinct final nets, order-sensitive pairs, #final states)."""
        locks = self._locks_among(effective)
        preds = {n: {a for (a, b) in locks if b == n} for n in effective}
        full = frozenset(effective)

        def enabled(ideal: frozenset) -> list[str]:
            return [n for n in effective if n not in ideal and preds[n] <= ideal]

        final_states = self._layer(full)
        nets = {self._net(k, st) for k, st in final_states.items()}
        n_states = len(final_states)

        # pairs: exists a reachable (ideal, state) and a common suffix where a;b and b;a end apart
        memo: dict[tuple, bool] = {}

        def differ(k1: tuple, s1: CaseState, k2: tuple, s2: CaseState, ideal: frozenset) -> bool:
            if k1 == k2:
                return False
            mk = (ideal, k1, k2)
            if mk in memo:
                return memo[mk]
            if ideal == full:
                res = self._net(k1, s1) != self._net(k2, s2)
            else:
                res = False
                for c in enabled(ideal):
                    a1, b1 = self._step(k1, s1, c)
                    a2, b2 = self._step(k2, s2, c)
                    if differ(a1, b1, a2, b2, ideal | {c}):
                        res = True
                        break
            memo[mk] = res
            return res

        pairs: set[tuple[str, str]] = set()
        if len(nets) > 1:  # a pair can only be order-sensitive if the subset disagrees overall
            ideals, queue = {frozenset()}, [frozenset()]
            while queue:  # every order ideal of this subset, via the enabled events
                cur = queue.pop()
                for c in enabled(cur):
                    if (cur | {c}) not in ideals:
                        ideals.add(cur | {c})
                        queue.append(cur | {c})
            for ideal in ideals:
                states = self._layer(ideal)
                en = enabled(ideal)
                for a, b in combinations(en, 2):
                    if tuple(sorted((a, b))) in pairs:
                        continue
                    for k, s in states.items():
                        ka, sa = self._step(k, s, a)
                        kb, sb = self._step(k, s, b)
                        kab, sab = self._step(ka, sa, b)
                        kba, sba = self._step(kb, sb, a)
                        if differ(kab, sab, kba, sba, ideal | {a, b}):
                            pairs.add(tuple(sorted((a, b))))
                            break
        return tuple(sorted(nets)), tuple(sorted(pairs)), n_states

    # ---- independent groups (cases with more than MAX_PLAYERS correctable events) -------
    def _pre(self, state: CaseState) -> Decimal:
        return pre_rounding(state.nodes, self.ctx)

    def _reachable_pre(self, group: Iterable[str]) -> set[Decimal]:
        """Every pre-rounding total reachable by correcting any subset of `group`, in any legal order."""
        g = sorted(group)
        return {self._pre(st) for r in range(len(g) + 1) for s in combinations(g, r)
                for st in self._layer(frozenset(s)).values()}

    def independent_groups(self) -> tuple[tuple[str, ...], ...]:
        """Split the effective players into groups whose effects on the net simply ADD UP, whatever the order.

        Two events share a group when one reads the other's stored value, or when their values are multiplied together
        in the net (price x quantity, and the exchange rate with every amount it converts). Rounding reads everything,
        but a group that only ever moves the total by whole rounding units cannot change what rounding does, so only
        the other groups join it. Anything that cannot be shown independent is kept together."""
        ctx = self.ctx
        eff = [n for n in self.players if self.op.noop_reason(n) is None]
        groups: list[set[str]] = [{n} for n in eff]

        def join(*members: str) -> None:
            hit = [g for g in groups if g & set(members)]
            if len(hit) > 1:
                for g in hit:
                    groups.remove(g)
                groups.append(set().union(*hit))

        kind = {n: ctx.type_of(n) for n in eff}
        converted = (GROSS_PRICE, GROSS_QTY, DISCOUNT, TAX)
        for a, b in combinations(eff, 2):
            multiplied = {kind[a], kind[b]} == {GROSS_PRICE, GROSS_QTY} or any(
                kind[x] == CURRENCY and kind[y] in converted for x, y in ((a, b), (b, a)))
            reads = (kind[b] != ROUNDING and a in ctx.upstream(b)) or (kind[a] != ROUNDING and b in ctx.upstream(a))
            if multiplied or reads:
                join(a, b)

        # Rounding matters when it is a player, or when there is no rounding event (then the total is rounded afresh).
        r = [n for n in eff if kind[n] == ROUNDING]
        if r or not ctx.nodes_of(ROUNDING):
            unit = Decimal(1).scaleb(-ctx.rounding_decimals)
            base = self._pre(self.op.observed)
            others = [g for g in groups if not g & set(r)]
            if any(len(g) > self.MAX_PLAYERS for g in others):
                return self._sorted_groups(groups)  # already too large to analyse
            uneven = [g for g in others if any((p - base) % unit for p in self._reachable_pre(g))]
            coupled = set(r).union(*uneven)
            if coupled:
                join(*coupled)
            # a value exactly halfway between two units, or a mode that is not round-to-nearest, breaks the argument
            inner = coupled - set(r)
            safe = ctx.rounding_mode in ("ROUND_HALF_UP", "ROUND_HALF_EVEN") and len(inner) <= self.MAX_PLAYERS
            if not safe or any(abs(p % unit) == unit / 2 for p in self._reachable_pre(inner)):
                join(*eff)

        # A lock between two groups that EACH depend on order would rule out some combinations: keep them together.
        for a, b in self.locks:
            ga, gb = (next((g for g in groups if x in g), None) for x in (a, b))
            if ga is not None and gb is not None and ga is not gb and len(ga) > 1 and len(gb) > 1:
                join(a, b)
        return self._sorted_groups(groups)

    def _sorted_groups(self, groups: Iterable[set[str]]) -> tuple[tuple[str, ...], ...]:
        return tuple(sorted((tuple(sorted(g)) for g in groups), key=lambda g: min(self._rank[n] for n in g)))

    def _search_groups(self, effective: Sequence[str]):
        """`_search`, put together from the independent groups: totals add up, order-sensitive pairs are the union."""
        base = self._net(self._obs_key, self.op.observed)
        members, shift, several = set(effective), Decimal(0), []
        for g in self._groups:
            part = tuple(n for n in g if n in members)
            if not part:
                continue
            if part not in self._group_search:
                self._group_search[part] = self._search(part)
            g_nets = self._group_search[part][0]
            if len(g_nets) == 1:
                shift += g_nets[0] - base  # this group moves the total by one fixed amount
            else:
                several.append(part)
        several = tuple(several)
        if several not in self._group_union:  # shared by every subset with the same order-sensitive part
            nets, pairs = {base}, set()
            for part in several:
                g_nets, g_pairs, _ = self._group_search[part]
                nets = {n + (m - base) for n in nets for m in g_nets}
                pairs.update(g_pairs)
            self._group_union[several] = tuple(sorted(nets)), tuple(sorted(pairs))
        nets, pairs = self._group_union[several]
        return nets, pairs, shift

    def _value_groups(self, order: Sequence[str]) -> Decimal:
        """v(S) for one application order, from the net change of each independent group."""
        base = self._net(self._obs_key, self.op.observed)
        net = base
        for g in self._groups:
            part = tuple(n for n in order if n in g)
            if part not in self._group_delta:
                key, state = self._obs_key, self.op.observed
                for n in part:
                    key, state = self._step(key, state, n)
                self._group_delta[part] = self._net(key, state) - base
            net += self._group_delta[part]
        target = compliant_net(self.op.observed, self.ctx) if self._target is None else self._target
        self._target = target
        return loss_of_deviation(target - base, self.ctx) - loss_of_deviation(target - net, self.ctx)

    # ---- public API ---------------------------------------------------------------
    def values_for_order(self, order: Sequence[str], groups: tuple[tuple[str, ...], ...] | None = None) -> dict[str, Decimal]:
        """v(S) for every subset S when its corrections are always applied in `order`, a permutation of the players.
        `groups`: the independent groups of a case that was split (CaseVerdict.groups), else None."""
        self._groups = groups
        value = (lambda s: self.op.replay(s, s).value) if groups is None else self._value_groups
        pos = {n: i for i, n in enumerate(order)}
        out = {}
        with localcontext() as dec:
            if groups is not None:
                dec.prec = 80
            for S in self.iter_subsets():
                out[subset_key(S)] = value(tuple(sorted(S, key=pos.__getitem__)))
        return out

    def check_subset(self, subset: Iterable[str]) -> SubsetVerdict:
        S = tuple(sorted(subset))
        for n in S:
            if n not in self.players:
                raise ValueError(f"{n!r} is not a player (correctable candidate) of this case")
        fs = frozenset(S)
        if fs in self._cache:
            return self._cache[fs]
        self.stats["subsets_checked"] += 1

        effective = tuple(n for n in S if self.op.noop_reason(n) is None)
        effective = S if len(effective) == len(S) else effective  # one tuple, not two
        locks_in = self._locks_among(effective)
        total_pairs = len(effective) * (len(effective) - 1) // 2
        if self._groups is None:
            (nets, dis_pairs, _), shift = self._search(effective), Decimal(0)
        else:
            nets, dis_pairs, shift = self._search_groups(effective)
        agree = len(nets) <= 1

        # invariant: only permutable pairs can disagree (locked pairs are never swapped)
        for a, b in dis_pairs:
            if (a, b) in locks_in or (b, a) in locks_in:
                raise ConfluenceInvariantError(f"locked pair {a},{b} reported order-sensitive")
            if self._permutable is not None and frozenset((a, b)) not in self._permutable:
                raise ConfluenceInvariantError(
                    f"pair {a},{b} is order-sensitive but constraint extraction did not call it permutable")

        resolution: OrderResolution | None = None
        if agree:
            verdict, order = PASS, self._canonical_legit_order(S)
        else:
            resolution = resolve_order(
                self.policy, list(S), self.model.correction_ids, dis_pairs,
                structural_pairs=self.locks, slots=self.ctx.slots,
            )
            verdict = resolution.classification
            order = tuple(resolution.sequence) if verdict == POLICY_ORDERED else None
            if order is not None:
                if sorted(order) != sorted(S):
                    raise ConfluenceInvariantError(f"policy order {order} is not a permutation of {S}")
                pos = {n: i for i, n in enumerate(order)}
                if any(a in pos and b in pos and pos[a] > pos[b] for (a, b) in self.locks):
                    raise ConfluenceInvariantError(f"policy order {order} violates a structural lock")

        value = None
        if order is not None:
            value = self.op.replay(S, order).value if self._groups is None else self._value_groups(order)

        v = SubsetVerdict(
            subset=S, verdict=verdict, agree=agree, effective=effective,
            unlocked_pairs=total_pairs - len(locks_in), locked_pairs=len(locks_in),
            disagreeing_pairs=dis_pairs, nets=nets, order_used=order, value=value,
            resolution=resolution, shift=shift,
        )
        self._cache[fs] = v
        return v

    def iter_subsets(self) -> Iterable[tuple[str, ...]]:
        for r in range(len(self.players) + 1):
            yield from combinations(self.players, r)

    MAX_PLAYERS = 10  # largest set of events that can affect each other; its orders are searched exhaustively
    MAX_TOTAL_PLAYERS = 16  # largest case overall: every one of the 2^n subsets is still reported

    def check_case(self) -> CaseVerdict:
        if len(self.players) <= self.MAX_PLAYERS:
            verdict = self._check_all()  # small enough for one search; the groups are only reported
            with localcontext() as dec:
                dec.prec = 80
                return replace(verdict, groups=self.independent_groups())
        head = f"{len(self.players)} correctable events ({', '.join(self.players)}): "
        tail = (" Lower max_events or max_hops to analyse a smaller candidate set (the result will then be marked "
                "partial). Nothing is estimated.")
        if len(self.players) > self.MAX_TOTAL_PLAYERS:
            raise ConfluenceTooLarge(f"{head}the exact check covers at most {self.MAX_TOTAL_PLAYERS}.{tail}")
        # Group results are added together, so carry enough digits for the sums to be exact.
        with localcontext() as dec:
            dec.prec = 80
            groups = self.independent_groups()
            largest = max(groups, key=len, default=())
            if len(largest) > self.MAX_PLAYERS:
                raise ConfluenceTooLarge(
                    f"{head}{len(largest)} of them affect each other ({', '.join(largest)}), and the exact order "
                    f"check is limited to {self.MAX_PLAYERS} of those.{tail}")
            self._groups = groups
            return replace(self._check_all(), groups=groups, split=True)

    def _check_all(self) -> CaseVerdict:
        subsets = {}
        for S in self.iter_subsets():
            v = self.check_subset(S)
            subsets[v.key] = v
        verdict = classify_case(v.verdict for v in subsets.values())
        stats = dict(self.stats)
        stats["subsets"] = len(subsets)
        stats["pairs_tested"] = sum(v.unlocked_pairs for v in subsets.values())
        stats["pairs_skipped_locked"] = sum(v.locked_pairs for v in subsets.values())
        stats["pairs_order_sensitive"] = sum(len(v.disagreeing_pairs) for v in subsets.values())
        return CaseVerdict(classification=verdict, players=self.players, subsets=subsets, stats=stats)
