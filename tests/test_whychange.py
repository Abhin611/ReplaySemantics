"""Why a total moved, and editing the money values no event owns (REF and the invoice total)."""
from decimal import Decimal
from pathlib import Path

import pytest

from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker
from replay_core.ledger import LedgerError, analyse, change_situation, extra_editable, fix_situation, run_change

ROOT = Path(__file__).resolve().parents[1] / "data" / "benchmark"
INDEX = load_benchmark_index(ROOT)
BUMP = {"unit_price": "1.10", "quantity": "0.90", "rate": "1.20", "fx_rate": "1.05", "amount": "1.50"}


def case(cid):
    return load_benchmark_case(ROOT, cid, max_hops=suggested_max_hops(INDEX[cid]))


def adds_up(ex):
    return abs(sum(Decimal(c["effect"]) for c in ex["causes"]) - Decimal(ex["move"])) < Decimal("1e-12")


@pytest.mark.parametrize("cid", sorted(INDEX))
def test_every_edit_of_every_case_is_explained_to_the_last_cent(cid):
    """For every node of every benchmark case: the causes add up to the whole move, the compliant total stays put, and the
    situation on the Analysis page shows the same total and loss as the run on Edit Scenario."""
    lc = case(cid)
    a = analyse(lc)
    fields = {**a["editable"], **a["editable_extra"]}
    edits = {n: {f: (str(Decimal(v) * Decimal(BUMP[f])) if f in BUMP else "1000000" if f == "total" else "1" if f == "decimals" else "ROUND_DOWN")
                 for f, v in fs.items()} for n, fs in fields.items()}
    everything = {n: fs for n, fs in edits.items()}
    for e in [*({n: fs} for n, fs in edits.items()), everything]:
        r = run_change(lc, e)["runs"][0]
        assert adds_up(r["explanation"]), (cid, e)
        s = change_situation(lc, e)
        t = s["analysis"]["totals"]
        assert Decimal(t["compliant_total"]) == Decimal(a["totals"]["compliant_total"])
        assert Decimal(t["posted_total"]) == Decimal(r["final_net"])
        assert Decimal(t["realised_loss"]) == Decimal(r["final_loss"])
        assert s["changed_values"] == r["changed"]


@pytest.mark.parametrize("cid", sorted(INDEX))
def test_typing_the_recorded_value_changes_nothing(cid):
    lc = case(cid)
    a = analyse(lc)
    for n, fs in {**a["editable"], **a["editable_extra"]}.items():
        r = run_change(lc, {n: fs})["runs"][0]
        assert r["changed"] == [] and Decimal(r["explanation"]["move"]) == 0, (cid, n)


def test_every_recommended_fix_is_explained():
    for cid in sorted(INDEX)[:20]:
        lc = case(cid)
        cv = ConfluenceChecker.from_loaded(lc).check_case()
        for sv in cv.subsets.values():
            if sv.order_used is None or not sv.subset:
                continue
            res = lc.operator().replay(sv.subset, sv.order_used)
            s = fix_situation(lc, res.state)
            assert adds_up(s["explanation"])
            assert Decimal(s["analysis"]["totals"]["realised_loss"]) == res.loss


def test_case_5_names_the_discount_as_the_critical_change():
    r = run_change(case("RSC-2026-00005"), {"e2": {"rate": "0.20"}, "e3": {"rate": "0.20"}})["runs"][0]
    ex = r["explanation"]
    assert "1,591,417.96 to 1,421,173.25" in ex["headline"]
    assert next(c for c in ex["causes"] if c["critical"])["node"] == "e2" and "discount rate on e2" in ex["critical"]
    assert "further away" in ex["causes"][0]["text"] and "416,877.48" in ex["result"]
    assert {c["kind"] for c in ex["causes"]} >= {"edited", "knock_on"}


def test_the_case_terms_and_the_invoice_total_can_be_edited():
    lc = case("RSC-2026-00005")
    assert set(extra_editable(lc)) == {"REF", "e4"} and set(extra_editable(lc)["REF"]) == {"unit_price", "quantity", "fx_rate"}
    r = run_change(lc, {"REF": {"unit_price": "300"}})["runs"][0]
    assert {(c["node"], c["field"]) for c in r["changed"]} >= {("REF", "unit_price"), ("e2", "amount"), ("e3", "amount")}
    r = run_change(lc, {"e4": {"total": "1700000"}, "e2": {"rate": "0.05"}})["runs"][0]
    assert Decimal(r["final_net"]) == 1700000 and "typed the invoice total" in " ".join(c["text"] for c in r["explanation"]["causes"])
    for bad in ({"e4": {"total": "abc"}}, {"e4": {"total": "NaN"}}, {"REF": {"tax_rate": "0.1"}}, {"REF": {"fx_rate": "NaN"}}, {"e1": {"x": "1"}}):
        with pytest.raises(LedgerError):
            run_change(lc, bad)


def test_billing_too_much_is_not_called_better():
    ex = run_change(case("RSC-2026-00005"), {"e4": {"total": "2000000"}})["runs"][0]["explanation"]
    assert "above it" in ex["result"] and "over-billed" in ex["result"] and "better" not in ex["result"]
