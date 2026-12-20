"""Phase 3 tests: Coalition-table generation, caching, and JSON/CSV export."""
import csv
import io
import json
from decimal import Decimal
from pathlib import Path

import pytest

from attribution.coalitions import (
    CSV_COLUMNS,
    CoalitionTableCache,
    build_coalition_table,
    export_coalitions_csv,
    export_coalitions_json,
)
from replay_core.benchmark_io import load_benchmark_case, load_benchmark_index, suggested_max_hops
from replay_core.confluence import ConfluenceChecker
from replay_core.replay import subset_key

REAL_BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def _load_verdict(root: Path, case_id: str):
    idx = load_benchmark_index(root)
    lc = load_benchmark_case(root, case_id, max_events=None, max_hops=suggested_max_hops(idx[case_id]))
    return lc, ConfluenceChecker.from_loaded(lc).check_case()


def test_coalition_table_structure_and_uniqueness(bench_root):
    cid = sorted(load_benchmark_index(bench_root))[0]
    _lc, cv = _load_verdict(bench_root, cid)
    table = build_coalition_table(cid, cv)

    n = len(cv.players)
    assert len(table.rows) == 2**n
    ids = [r.coalition_id for r in table.rows]
    assert len(ids) == len(set(ids)), "all coalition IDs must be unique"
    # Empty coalition first, full coalition last
    assert table.rows[0].coalition_id == ""
    assert table.rows[0].size == 0
    assert table.rows[-1].coalition_id == subset_key(sorted(cv.players))
    assert table.rows[-1].size == n
    # Matches CaseVerdict values exactly
    assert table.values_map() == cv.coalition_values()


def test_improvement_vs_empty_matches_values(bench_root):
    cid = sorted(load_benchmark_index(bench_root))[0]
    _lc, cv = _load_verdict(bench_root, cid)
    table = build_coalition_table(cid, cv)
    empty = table.empty_value
    for r in table.rows:
        if r.value is None or empty is None:
            assert r.improvement_vs_empty is None
        else:
            assert r.improvement_vs_empty == r.value - empty


def test_blocked_coalitions_carry_reason_and_null_value(bench_root):
    idx = load_benchmark_index(bench_root)
    blocked_case = None
    for cid in sorted(idx):
        _lc, cv = _load_verdict(bench_root, cid)
        if not cv.attribution_allowed:
            blocked_case = (cid, cv)
            break
    assert blocked_case is not None
    cid, cv = blocked_case
    table = build_coalition_table(cid, cv)
    assert not table.attribution_allowed
    assert table.blocked_count > 0
    blocked_rows = [r for r in table.rows if not r.valid]
    assert blocked_rows
    for r in blocked_rows:
        assert r.verdict == "BLOCKED"
        assert r.value is None
        assert r.improvement_vs_empty is None
        assert r.blocked_reason_code is not None
        assert r.blocked_reason is not None


def test_json_and_csv_export_consistency_and_determinism(bench_root):
    cid = sorted(load_benchmark_index(bench_root))[0]
    _lc, cv = _load_verdict(bench_root, cid)
    t1 = build_coalition_table(cid, cv)
    t2 = build_coalition_table(cid, cv)

    j1 = export_coalitions_json(t1, pretty=False)
    j2 = export_coalitions_json(t2, pretty=False)
    assert j1 == j2
    parsed = json.loads(j1)
    assert parsed["case_id"] == cid
    assert len(parsed["rows"]) == len(t1.rows)

    c1 = export_coalitions_csv(t1)
    c2 = export_coalitions_csv(t2)
    assert c1 == c2
    reader = csv.DictReader(io.StringIO(c1))
    assert tuple(reader.fieldnames) == CSV_COLUMNS
    csv_rows = list(reader)
    assert len(csv_rows) == len(parsed["rows"])
    for jr, cr in zip(parsed["rows"], csv_rows):
        assert jr["coalition_id"] == cr["coalition_id"]
        assert (jr["value"] or "") == cr["value"]
        assert jr["verdict"] == cr["verdict"]
        if jr["valid"]:
            assert Decimal(jr["value"]) == Decimal(cr["value"])


def test_cache_avoids_rebuilds(bench_root):
    cid = sorted(load_benchmark_index(bench_root))[0]
    lc, cv = _load_verdict(bench_root, cid)
    cache = CoalitionTableCache(max_entries=4)
    key = (cid, lc.policy.fingerprint(), "default")
    t1 = cache.get_or_build(key, cid, cv)
    t2 = cache.get_or_build(key, cid, cv)
    assert t1 is t2
    assert cache.misses == 1 and cache.hits == 1
    cache.clear()
    assert cache.hits == 0 and cache.misses == 0


@pytest.mark.skipif(not REAL_BENCH.exists(), reason="data/benchmark not present")
def test_real_blocked_case_export_has_no_numeric_blocked_cells():
    idx = load_benchmark_index(REAL_BENCH)
    cid = "RSC-2026-00059" if "RSC-2026-00059" in idx else sorted(idx)[0]
    _lc, cv = _load_verdict(REAL_BENCH, cid)
    table = build_coalition_table(cid, cv)
    csv_text = export_coalitions_csv(table)
    for row in csv.DictReader(io.StringIO(csv_text)):
        if row["verdict"] == "BLOCKED":
            assert row["valid"] == "false"
            assert row["value"] == ""
            assert row["improvement_vs_empty"] == ""
