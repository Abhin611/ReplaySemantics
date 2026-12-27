"""
coalitions.py
-------------
Member 3 -- Deterministic coalition-table generation, caching, and JSON/CSV export.

Reuses ConfluenceChecker's CaseVerdict directly (never duplicates replay or subset
evaluation). Every row is ordered deterministically by (size, sorted member ids).
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from replay_core.confluence import CaseVerdict, SubsetVerdict
from replay_core.replay import subset_key

DISPLAY_QUANT = Decimal("0.000001")

CSV_COLUMNS = (
    "case_id",
    "coalition_id",
    "members",
    "size",
    "verdict",
    "valid",
    "value",
    "value_display",
    "improvement_vs_empty",
    "agree",
    "order_used",
    "disagreeing_pairs",
    "applied_rules",
    "blocked_reason_code",
    "blocked_reason",
)


def _dec_str(d: Decimal | None) -> str | None:
    if d is None:
        return None
    if not d.is_finite():
        raise ValueError(f"non-finite Decimal value in coalition table: {d!r}")
    if d == 0:
        return "0"
    s = format(d, "f")
    return "0" if s in ("-0", "") else s


def _display_str(d: Decimal | None) -> str | None:
    if d is None:
        return None
    if not d.is_finite():
        raise ValueError(f"non-finite Decimal value in coalition table: {d!r}")
    return str(d.quantize(DISPLAY_QUANT, rounding=ROUND_HALF_EVEN))


def _blocked_reason(sv: SubsetVerdict) -> tuple[str | None, str | None]:
    if not sv.blocked:
        return None, None
    res = sv.resolution
    code = res.reason_code if res is not None else "BLOCKED"
    if res is not None and res.unresolved_pairs:
        pairs_str = ", ".join(f"{a}/{b}" for a, b in res.unresolved_pairs)
        msg = f"Orders disagree on pair(s) {pairs_str} and policy provides no authoritative order ({code})."
    else:
        msg = f"Orders disagree and policy does not resolve the ordering ({code})."
    return code, msg


@dataclass(frozen=True, slots=True)
class CoalitionRow:
    case_id: str
    coalition_id: str  # canonical subset_key ("" for empty set)
    members: tuple[str, ...]
    size: int
    verdict: str  # PASS | POLICY_ORDERED | BLOCKED
    valid: bool
    value: Decimal | None
    improvement_vs_empty: Decimal | None
    agree: bool
    order_used: tuple[str, ...] | None
    disagreeing_pairs: tuple[tuple[str, str], ...]
    applied_rules: tuple[str, ...]
    blocked_reason_code: str | None
    blocked_reason: str | None

    @property
    def label(self) -> str:
        return self.coalition_id if self.coalition_id else "∅"

    def to_dict(self, compact: bool = False) -> dict[str, Any]:
        if compact:
            return {"coalition_id": self.coalition_id, "members": list(self.members), "verdict": self.verdict,
                    "valid": self.valid, "value": _dec_str(self.value)}
        return {
            "coalition_id": self.coalition_id,
            "label": self.label,
            "members": list(self.members),
            "size": self.size,
            "verdict": self.verdict,
            "valid": self.valid,
            "value": _dec_str(self.value),
            "value_display": _display_str(self.value),
            "improvement_vs_empty": _dec_str(self.improvement_vs_empty),
            "improvement_vs_empty_display": _display_str(self.improvement_vs_empty),
            "agree": self.agree,
            "order_used": list(self.order_used) if self.order_used is not None else None,
            "disagreeing_pairs": [list(p) for p in self.disagreeing_pairs],
            "applied_rules": list(self.applied_rules),
            "blocked_reason_code": self.blocked_reason_code,
            "blocked_reason": self.blocked_reason,
        }

    def to_csv_row(self) -> dict[str, str]:
        return {
            "case_id": self.case_id,
            "coalition_id": self.coalition_id,
            "members": "|".join(self.members),
            "size": str(self.size),
            "verdict": self.verdict,
            "valid": "true" if self.valid else "false",
            "value": "" if self.value is None else (_dec_str(self.value) or "0"),
            "value_display": "" if self.value is None else (_display_str(self.value) or "0.000000"),
            "improvement_vs_empty": ""
            if self.improvement_vs_empty is None
            else (_dec_str(self.improvement_vs_empty) or "0"),
            "agree": "true" if self.agree else "false",
            "order_used": "" if self.order_used is None else "|".join(self.order_used),
            "disagreeing_pairs": ";".join(f"{a}/{b}" for a, b in self.disagreeing_pairs),
            "applied_rules": "|".join(self.applied_rules),
            "blocked_reason_code": self.blocked_reason_code or "",
            "blocked_reason": self.blocked_reason or "",
        }


@dataclass(frozen=True)
class CoalitionTable:
    case_id: str
    classification: str
    attribution_allowed: bool
    players: tuple[str, ...]
    rows: tuple[CoalitionRow, ...]
    empty_value: Decimal | None
    full_value: Decimal | None
    blocked_count: int

    def get(self, members: tuple[str, ...] | list[str] | str) -> CoalitionRow | None:
        key = members if isinstance(members, str) else subset_key(members)
        for row in self.rows:
            if row.coalition_id == key:
                return row
        return None

    def values_map(self) -> dict[str, Decimal | None]:
        return {r.coalition_id: r.value for r in self.rows}

    def to_dict(self, max_rows: int | None = None, compact: bool = False) -> dict[str, Any]:
        """`max_rows` lists only the first rows (smallest coalitions); every count still covers the whole table.
        `compact` keeps only what is needed to work the shares out again (coalition, verdict, value)."""
        rows = self.rows if max_rows is None else self.rows[:max_rows]
        return {
            "case_id": self.case_id,
            "classification": self.classification,
            "attribution_allowed": self.attribution_allowed,
            "players": list(self.players),
            "total_coalitions": len(self.rows),
            "valid_coalitions": sum(1 for r in self.rows if r.valid),
            "blocked_coalitions": self.blocked_count,
            "empty_value": _dec_str(self.empty_value),
            "full_value": _dec_str(self.full_value),
            **({"rows_omitted": len(self.rows) - len(rows)} if len(rows) < len(self.rows) else {}),
            "rows": [r.to_dict(compact) for r in rows],
        }


def build_coalition_table(case_id: str, verdict: CaseVerdict) -> CoalitionTable:
    """Build a deterministic CoalitionTable directly from a CaseVerdict."""
    ordered_players = tuple(sorted(verdict.players))
    empty_sv = verdict.subsets.get("")
    empty_val = empty_sv.value if empty_sv is not None else None
    full_key = subset_key(ordered_players)
    full_sv = verdict.subsets.get(full_key)
    full_val = full_sv.value if full_sv is not None else None

    rows: list[CoalitionRow] = []
    seen: dict[tuple, tuple] = {}  # equal tuples are stored once: a 16-event case has 65,536 rows
    # Sort strictly by (subset size, canonical member tuple) for total determinism
    for sv in sorted(verdict.subsets.values(), key=lambda s: (len(s.subset), tuple(sorted(s.subset)))):
        members = tuple(sorted(sv.subset))
        key = subset_key(members)
        val = sv.value
        valid = (not sv.blocked) and (val is not None)
        improvement = (val - empty_val) if (val is not None and empty_val is not None) else None
        applied = tuple(sorted(sv.resolution.applied_rules)) if sv.resolution is not None else ()
        code, reason = _blocked_reason(sv)
        dis_pairs = tuple(sorted(tuple(sorted(p)) for p in sv.disagreeing_pairs))
        applied, dis_pairs = seen.setdefault(applied, applied), seen.setdefault(dis_pairs, dis_pairs)
        rows.append(
            CoalitionRow(
                case_id=case_id,
                coalition_id=key,
                members=members,
                size=len(members),
                verdict=sv.verdict,
                valid=valid,
                value=val,
                improvement_vs_empty=improvement,
                agree=sv.agree,
                order_used=tuple(sv.order_used) if sv.order_used is not None else None,
                disagreeing_pairs=dis_pairs,
                applied_rules=applied,
                blocked_reason_code=code,
                blocked_reason=reason,
            )
        )

    blocked_count = sum(1 for r in rows if not r.valid)
    return CoalitionTable(
        case_id=case_id,
        classification=verdict.classification,
        attribution_allowed=verdict.attribution_allowed,
        players=ordered_players,
        rows=tuple(rows),
        empty_value=empty_val,
        full_value=full_val,
        blocked_count=blocked_count,
    )


class CoalitionTableCache:
    """Simple deterministic in-memory cache avoiding redundant CoalitionTable builds."""

    def __init__(self, max_entries: int = 512) -> None:
        self._max_entries = max_entries
        self._store: dict[tuple[Any, ...], CoalitionTable] = {}
        self.hits = 0
        self.misses = 0

    def get_or_build(self, cache_key: tuple[Any, ...], case_id: str, verdict: CaseVerdict) -> CoalitionTable:
        hit = self._store.get(cache_key)
        if hit is not None:
            self.hits += 1
            return hit
        self.misses += 1
        table = build_coalition_table(case_id, verdict)
        if len(self._store) >= self._max_entries:
            oldest = next(iter(self._store))
            del self._store[oldest]
        self._store[cache_key] = table
        return table

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0


def export_coalitions_json(table: CoalitionTable, *, pretty: bool = True) -> str:
    """Deterministic JSON export of a CoalitionTable."""
    if pretty:
        return json.dumps(table.to_dict(), sort_keys=True, indent=2, ensure_ascii=False)
    return json.dumps(table.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def export_coalitions_csv(table: CoalitionTable) -> str:
    """Deterministic CSV export (fixed column order, LF line endings, exact decimal strings)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in table.rows:
        writer.writerow(row.to_csv_row())
    return buf.getvalue()
