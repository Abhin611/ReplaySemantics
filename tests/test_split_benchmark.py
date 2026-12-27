"""Cases 61-65: more than 10 correctable events, so the checker splits them into independent groups.

Their sealed truth comes from reference_sim's large-case oracle, which is first checked here against the plain
every-order oracle on cases small enough for both."""
import random
from decimal import Decimal
from fractions import Fraction
from itertools import permutations

import pytest

from policy_engine.benchmark import generator as gen
from policy_engine.benchmark import reference_sim as ref
from policy_engine.benchmark.evaluate import load_truth, score_case
from policy_engine.schema import load_policy
from replay_core.run_case import run_case

ROOT = "data/benchmark"
CASES = {f"RSC-2026-{61 + i:05d}": n for i, n in enumerate((11, 12, 13, 14, 16))}


@pytest.fixture(scope="module")
def truth():
    return load_truth(ROOT)


def _draw(variant, adjustments, hops, seed, policy=gen.P1):
    spec = gen.MatrixSpec("BOTH", "x", hops, policy, False, variant, adjustments=adjustments)
    draft = gen.build_matrix_draft(spec, random.Random(seed))
    return draft, gen.multihop_structural_pairs(draft, gen.multihop_timestamps(draft))


def _large(draft, pairs, core_cap=7):
    """The large-case oracle, called on a case of any size."""
    old, ref.MAX_BRUTE_FORCE = ref.MAX_BRUTE_FORCE, 0
    try:
        return ref.compute_truth(draft.base, draft.events, draft.loss_spec, load_policy(draft.policy_version).to_dict(), pairs)
    finally:
        ref.MAX_BRUTE_FORCE = old


def test_the_large_oracle_equals_trying_every_order():
    same = 0
    for seed in range(60):
        variant, adj = [("DT+price", 2), ("TR+currency", 2), ("DTR+qty", 2), ("TR+price", 3), ("DD2T+qty", 1)][seed % 5]
        draft, pairs = _draw(variant, adj, 2 + seed % 2, seed)
        plain = ref.compute_truth(draft.base, draft.events, draft.loss_spec, load_policy(gen.P1).to_dict(), pairs)
        try:
            large = _large(draft, pairs)
        except ref.OracleTooLarge:  # one of the conditions of its argument does not hold: it refuses, never guesses
            continue
        assert large == plain, seed
        same += 1
    assert same >= 30


def test_the_large_oracle_refuses_what_it_cannot_prove():
    draft, pairs = _draw("DTR+qty", 2, 2, 1)
    adj = next(e for e in draft.events.values() if e["kind"] == "adjustment")
    adj["compliant"]["amount"] += Decimal("0.003")
    with pytest.raises(ref.OracleTooLarge, match="whole cents"):
        _large(draft, pairs)
    draft, pairs = _draw("DTR+qty", 2, 2, 1, policy=gen.P3)  # P3 orders nothing
    with pytest.raises(ref.OracleTooLarge):
        _large(draft, pairs)


def test_five_policy_ordered_cases_with_11_to_16_correctable_events(truth):
    assert len(truth) == 65
    for cid, n in CASES.items():
        t = truth[cid]
        assert t["classification"] == "POLICY_ORDERED" and t["design"]["policy"] == gen.P1, cid
        assert len(t["active_event_ids"]) == n and len(t["coalition_values"]) == 2 ** n, cid
        assert "BLOCKED" not in t["subset_verdicts"].values(), cid


@pytest.mark.parametrize("cid", list(CASES))
def test_the_split_check_matches_the_sealed_truth_on_every_subset(cid, truth):
    t, run = truth[cid], run_case(ROOT, cid)
    cv = run.verdict
    assert cv.split and run.loaded.limits["complete"] and cv.classification == "POLICY_ORDERED"
    assert sorted(len(g) for g in cv.groups)[-2] == 1 < len(cv.groups[0])  # one group that interacts, the rest on their own
    assert {k: v.verdict for k, v in cv.subsets.items()} == t["subset_verdicts"]
    assert all(abs(v.value - Decimal(t["coalition_values"][k])) <= Decimal("0.000001") for k, v in cv.subsets.items())
    s = score_case(t, run.prediction)
    assert s["classification_correct"] and not s["false_attribution"]
    assert Decimal(s["max_abs_shapley_error"]) <= Decimal("0.000001")
    # and against the operator itself, one correction at a time, for random subsets in the order the verdict chose
    op = run.loaded.operator()
    for key in random.Random(cid).sample(sorted(cv.subsets), 40):
        sv = cv.subsets[key]
        assert op.replay(sv.subset, sv.order_used).value == sv.value, key


def test_shapley_for_many_players_equals_the_formula_term_by_term(monkeypatch):
    from attribution import shapley
    rng = random.Random(3)
    players = [f"e{i}" for i in range(1, 9)]
    values = {",".join(sorted(p for b, p in enumerate(players) if m >> b & 1)): Decimal(rng.randint(-9999, 99999)) / 1000
              for m in range(256)}
    small = shapley.compute_shapley(players, values, classification="PASS")
    monkeypatch.setattr(shapley, "MAX_LISTED_PLAYERS", 5)
    large = shapley.compute_shapley(players, values, classification="PASS")
    assert large.marginals is None and small.marginals is not None
    assert large.values_exact == small.values_exact and large.efficiency_holds
    assert large.values_display == small.values_display and large.efficiency_target == small.efficiency_target


def test_replay_console_and_attribution_look_at_the_same_events_on_every_case():
    from fastapi.testclient import TestClient

    from api import app as api
    client = TestClient(api.app)
    ids = sorted(load_truth(ROOT))
    assert len(ids) == 65
    for cid in ids:
        r = client.get(f"/api/cases/{cid}/replay").json()
        t = client.get(f"/api/cases/{cid}/coalitions").json()
        s3, s5 = r["stage_3_confluence_checks"], r["stage_5_verdict"]
        assert sorted(s3["players"]) == t["players"] and s3["num_subsets"] == t["total_coalitions"], cid
        assert s5["classification"] == t["classification"], cid
        assert s5["coalition_values"].keys() == {x["coalition_id"] for x in t["rows"]}, cid
        assert all(x["value"] is None or Decimal(s5["coalition_values"][x["coalition_id"]]) == Decimal(x["value"])
                   for x in t["rows"]), cid
        assert sorted(e for g in s3["groups"] for e in g) == sorted(
            n["event_id"] for n in r["node_status"] if n["role"] == "effective"), cid
        assert s3["split"] == (len(s3["players"]) > 10) and "not yet wired" not in s5["shapley_status"], cid
        for p in r["stage_4_policy_resolution"]["pair_details"]:  # every listed pair can be opened with Run change
            assert client.get(f"/api/cases/{cid}/scenario", params={"subset": f"{p['a']},{p['b']}"}).status_code == 200, (cid, p)


def test_the_largest_case_sends_a_shortened_list_but_exports_everything():
    from fastapi.testclient import TestClient

    from api import app as api
    client, url = TestClient(api.app), "/api/cases/RSC-2026-00061"
    t = client.get(f"{url}/coalitions").json()
    assert t["total_coalitions"] == 2048 and len(t["rows"]) == 1024 == t["rows_omitted"]
    assert len(client.get(f"{url}/coalitions", params={"format": "csv"}).text.strip().splitlines()) == 2049
    art = client.get(f"{url}/evidence").json()
    assert len(art["coalition_table"]["rows"]) == 2048
    from attribution.evidence import verify_evidence_artifact
    assert verify_evidence_artifact(art)["valid"]


def test_naive_baseline_still_replays_every_subset_in_the_canonical_order():
    from replay_core.baselines import naive_sequential
    from replay_core.replay import subset_key
    for cid in ("RSC-2026-00058", "RSC-2026-00052"):
        op = run_case(ROOT, cid).loaded.operator()
        got = naive_sequential(op)["coalition_values"]
        assert all(Decimal(v) == op.replay(k.split(",") if k else []).value for k, v in got.items()) and subset_key(op.ctx.active_nodes()) in got
