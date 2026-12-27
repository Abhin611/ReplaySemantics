"""Cases with more than 10 correctable events: independent groups give the same answer as one full search."""
import random
from dataclasses import replace
from decimal import Decimal as Dc
from decimal import localcontext
from types import SimpleNamespace as NS

import pytest

from attribution.shapley import compute_shapley_from_verdict
from policy_engine import CaseReference, build_case, load_policy
from policy_engine.domain import LossSpec
from policy_engine.ordering import BLOCKED, PASS, POLICY_ORDERED
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker, ConfluenceTooLarge
from replay_core.replay import ReplayOperator

P1, P3 = "P-2026-Q3-001", "P-2026-Q3-003"


def ev(i, act, **attrs):
    return NS(event_id=i, activity=act, attributes={k: str(v) for k, v in attrs.items()})


def core(rounding=True):
    out = [ev("p", "Override Unit Price", unit_price=80), ev("d1", "Apply Discount", rate="0.15", slot=1),
           ev("t", "Apply Tax Code", rate="0.12")]
    return out + ([ev("r", "Apply Rounding", decimals=0, mode="ROUND_DOWN")] if rounding else [])


def adjustments(n, amount=lambda i: f"-{i + 1}.25"):
    return [ev(f"a{i:02d}", "Post Manual Adjustment", amount=amount(i)) for i in range(n)]


def make(events, policy=P1, locks=(), loss=None, **ctx):
    ref = CaseReference(Dc(100), Dc(10), Dc("0.18"), Dc("1"), loss=loss or LossSpec(),
                        authorized_discount_rates={1: Dc("0.05"), 2: Dc("0.02"), 3: Dc("0.01")})
    pol = load_policy(policy)
    m = build_case(events, pol, ref, ev("tgt", "Post Invoice"))
    if ctx:
        from policy_engine.domain import recompute_chain
        c = replace(m.ctx, **ctx)
        m = replace(m, ctx=c, observed=recompute_chain(m.observed, c))
    return ConfluenceChecker(ReplayOperator(m), pol, structural_pairs=locks)


def both_ways(build):
    """(full search, grouped search, groups) of the same case, in the same arithmetic."""
    with localcontext() as d:
        d.prec = 80
        full, grouped = build(), build()
        grouped._groups = grouped.independent_groups()
        return full._check_all(), grouped._check_all(), grouped._groups


def assert_same(full, grouped, label=""):
    assert full.classification == grouped.classification, label
    assert set(full.subsets) == set(grouped.subsets)
    for k, a in full.subsets.items():
        b = grouped.subsets[k]
        assert (a.verdict, a.agree, a.disagreeing_pairs, a.distinct_nets, a.order_used, a.value) == \
               (b.verdict, b.agree, b.disagreeing_pairs, b.distinct_nets, b.order_used, b.value), (label, k)


def test_every_benchmark_case_gives_the_same_answer_both_ways():
    """Every case small enough to search whole. The other 5 are compared with the sealed truth in test_split_benchmark."""
    root, compared = "data/benchmark", 0
    for cid, entry in load_benchmark_index(root).items():
        lc = load_benchmark_case(root, cid, max_hops=suggested_max_hops(entry))
        if len(ConfluenceChecker.from_loaded(lc).players) > ConfluenceChecker.MAX_PLAYERS:
            continue
        compared += 1
        full, grouped, _ = both_ways(lambda: ConfluenceChecker.from_loaded(lc))
        assert_same(full, grouped, cid)
    assert compared == 60


def _random_case(rng):
    pool = [ev("p", "Override Unit Price", unit_price=rng.choice(["80", "99.995"])),
            ev("q", "Adjust Quantity", quantity=rng.choice([8, 9])),
            ev("d1", "Apply Discount", rate="0.15", slot=1), ev("d2", "Apply Discount", rate="0.10", slot=2),
            ev("d3", "Apply Discount", rate="0.0333", slot=3), ev("t", "Apply Tax Code", rate="0.12"),
            ev("c", "Convert Currency", fx_rate=rng.choice(["0.9871", "1.5"])),
            ev("r", "Apply Rounding", decimals=rng.choice([0, 1]), mode="ROUND_DOWN")]
    events = rng.sample(pool, rng.randint(0, 4)) + adjustments(
        rng.randint(1, 3), lambda i: rng.choice(["-5.25", "40", "-0.005", "0.013", "-120.10", "7.5"]))
    ids = [e.event_id for e in events]
    rng.shuffle(ids)
    locks = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:] if rng.random() < 0.15]
    loss = rng.choice([LossSpec(), LossSpec("absolute"), LossSpec("threshold", Dc(20), Dc(500))])
    ctx = {"stacking_mode": rng.choice(["multiplicative", "additive"]),
           "rounding_mode": rng.choice(["ROUND_HALF_UP", "ROUND_HALF_UP", "ROUND_HALF_EVEN", "ROUND_DOWN"]),
           "rounding_decimals": rng.choice([0, 2, 2])}
    policy = rng.choice([P1, P3])
    return lambda: make(events, policy, locks, loss, **ctx)


def test_random_cases_give_the_same_answer_both_ways():
    rng, split, disagree = random.Random(20), 0, 0
    for n in range(250):
        full, grouped, groups = both_ways(_random_case(rng))
        assert_same(full, grouped, n)
        several = len(groups) > 1
        split += several
        disagree += several and any(not v.agree for v in full.subsets.values())
    assert split > 80 and disagree > 20  # the comparison really exercised split, order-sensitive cases


def test_whole_cent_adjustments_stand_alone_but_fractions_join_the_rounding_event():
    price = ev("p", "Override Unit Price", unit_price="80.001")
    ch = make([price, *core()[1:]] + adjustments(3))
    assert [g for g in ch.independent_groups() if len(g) > 1] == [("d1", "p", "r", "t")]
    ch = make([price, *core()[1:]] + adjustments(2) + [ev("f", "Post Manual Adjustment", amount="0.003")])
    assert ("d1", "f", "p", "r", "t") in ch.independent_groups()


@pytest.mark.parametrize("policy, verdict", [(P1, POLICY_ORDERED), (P3, BLOCKED)])
def test_fourteen_events_are_answered_exactly(policy, verdict):
    ch = make(core() + adjustments(10), policy)
    cv = ch.check_case()
    assert len(cv.players) == 14 and len(cv.subsets) == 2 ** 14 and cv.classification == verdict
    rng = random.Random(3)
    for key in rng.sample(sorted(cv.subsets), 60):  # independent replay of the chosen order
        v = cv.subsets[key]
        if v.order_used is not None:
            assert v.value == ch.op.replay(v.subset, v.order_used).value
    shap = compute_shapley_from_verdict(cv)
    assert shap.is_valid == (verdict != BLOCKED)
    if shap.is_valid:
        assert shap.efficiency_holds
        d = shap.to_dict()
        assert d["marginals"] is None and "coalition table" in d["marginals_omitted"]  # 114,688 terms are not listed
        assert shap.values["a00"] == Dc("1.25")  # it only ever adds its own 1.25


def test_eleven_independent_events_pass():
    cv = make(adjustments(11)).check_case()
    assert cv.classification == PASS and all(v.agree for v in cv.subsets.values())


def test_too_many_events_that_affect_each_other_are_refused():
    ch = make(core() + adjustments(8, lambda i: f"-{i + 1}.003"))  # sub-cent amounts all feed the rounding event
    with pytest.raises(ConfluenceTooLarge, match="affect each other.*Nothing is estimated"):
        ch.check_case()


def test_more_than_the_total_limit_is_refused():
    with pytest.raises(ConfluenceTooLarge, match="at most 16"):
        make(adjustments(17)).check_case()
