"""
shapley.py
----------
Member 3 -- Production exact Shapley attribution over real replay coalition values.

Formula:
    phi_i = sum_{S subset N \\ {i}} [ |S|! (n - |S| - 1)! / n! ] * [ v(S U {i}) - v(S) ]

Design rules:
  * Exact Fraction arithmetic for all Shapley weights, marginal sums, and efficiency checks.
  * Decimal for money inputs/outputs (floats are rejected to avoid binary rounding errors).
  * Quantization to 6 dp is for display only; exact Fractions are always retained.
  * BLOCKED cases, attribution_allowed=False, or any missing / None coalition value produce
    a clean status="withheld" result with NO numeric shares -- never raises silently and
    never emits misleading numbers.
  * Deterministic ordering: players sorted, subsets ordered by (size, sorted ids).
  * Never imports or calls reference_sim.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from fractions import Fraction
from itertools import combinations
from math import factorial, lcm
from typing import Any, Mapping, Sequence

from replay_core.confluence import CaseVerdict, ConfluenceChecker
from replay_core.replay import subset_key

MAX_PLAYERS = ConfluenceChecker.MAX_TOTAL_PLAYERS
MAX_LISTED_PLAYERS = 10  # above this the step-by-step terms are left out of the JSON (16 players have 524,288)
DISPLAY_QUANT = Decimal("0.000001")
EXACT_DECIMAL_PREC = 28


class AttributionError(ValueError):
    """Invalid input passed to the Shapley attribution engine."""


class AttributionTooLarge(AttributionError):
    """More than MAX_PLAYERS players requested for exact Shapley computation."""


class AttributionWithheldError(AttributionError):
    """A numeric Shapley dict was requested (via adapter) for a BLOCKED/withheld case."""


def _to_exact_fraction(x: Decimal | Fraction | int | str, label: str = "value") -> Fraction:
    """Convert exact money values (Decimal, Fraction, int, numeric str) to Fraction.
    Floats are explicitly rejected."""
    if isinstance(x, bool):
        raise TypeError(f"booleans are not valid financial values ({label})")
    if isinstance(x, float):
        raise TypeError(f"floats are not allowed in financial attribution ({label}); pass Decimal, Fraction, or str")
    if isinstance(x, Fraction):
        return x
    if isinstance(x, Decimal):
        if not x.is_finite():
            raise AttributionError(f"non-finite Decimal value not allowed ({label}): {x!r}")
        return Fraction(x)
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, str):
        try:
            d = Decimal(x)
        except InvalidOperation as exc:
            raise AttributionError(f"invalid decimal string for {label}: {x!r}") from exc
        if not d.is_finite():
            raise AttributionError(f"non-finite decimal string not allowed ({label}): {x!r}")
        return Fraction(d)
    raise TypeError(f"unsupported type {type(x).__name__} for {label}")


def fraction_to_decimal(f: Fraction, quant: Decimal | None = DISPLAY_QUANT) -> Decimal:
    """Convert a Fraction to Decimal using high-precision division before optional rounding."""
    with localcontext() as ctx:
        ctx.prec = max(EXACT_DECIMAL_PREC, len(str(abs(f.numerator))) + len(str(abs(f.denominator))) + 8)
        d = Decimal(f.numerator) / Decimal(f.denominator)
    if quant is not None:
        return d.quantize(quant, rounding=ROUND_HALF_EVEN)
    # Normalize trailing zeros only if it stays strictly equal in Fraction
    norm = d.normalize()
    if Fraction(norm) == f:
        return norm
    return d


def fraction_to_dict(f: Fraction) -> dict[str, Any]:
    """Exact JSON-safe representation of a Fraction."""
    return {"numerator": str(f.numerator), "denominator": str(f.denominator), "ratio": f"{f.numerator}/{f.denominator}"}


def _plain_decimal_str(d: Decimal) -> str:
    """Exact decimal string without scientific notation."""
    if d == 0:
        return "0"
    s = format(d, "f")
    return "0" if s in ("-0", "") else s


@dataclass(frozen=True)
class MarginalContribution:
    """One term S subset N \\ {i} in the Shapley sum for player i."""

    subset: tuple[str, ...]
    subset_key: str
    value_without: Fraction
    value_with: Fraction
    marginal: Fraction
    weight_numerator: int
    weight_denominator: int
    weighted_contribution: Fraction

    @property
    def weight(self) -> Fraction:
        return Fraction(self.weight_numerator, self.weight_denominator)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subset": list(self.subset),
            "subset_key": self.subset_key,
            "v_without": _plain_decimal_str(fraction_to_decimal(self.value_without, quant=None)),
            "v_without_exact": fraction_to_dict(self.value_without),
            "v_with": _plain_decimal_str(fraction_to_decimal(self.value_with, quant=None)),
            "v_with_exact": fraction_to_dict(self.value_with),
            "marginal": _plain_decimal_str(fraction_to_decimal(self.marginal, quant=None)),
            "marginal_exact": fraction_to_dict(self.marginal),
            "weight_numerator": self.weight_numerator,
            "weight_denominator": self.weight_denominator,
            "weight_ratio": f"{self.weight_numerator}/{self.weight_denominator}",
            "weighted_contribution": _plain_decimal_str(fraction_to_decimal(self.weighted_contribution, quant=None)),
            "weighted_contribution_display": str(fraction_to_decimal(self.weighted_contribution, quant=DISPLAY_QUANT)),
            "weighted_contribution_exact": fraction_to_dict(self.weighted_contribution),
        }


@dataclass(frozen=True)
class ShapleyResult:
    """Complete deterministic result of exact Shapley attribution."""

    status: str  # "valid" | "withheld"
    attribution_allowed: bool
    classification: str | None
    reason: str | None
    players: tuple[str, ...]
    values_exact: dict[str, Fraction] | None
    values: dict[str, Decimal] | None  # high-precision exact (or 28-digit Decimal if non-terminating)
    values_display: dict[str, Decimal] | None  # quantized to 6 dp for display only
    empty_value: Fraction | None
    grand_coalition_value: Fraction | None
    efficiency_target: Fraction | None  # v(N) - v(empty)
    efficiency_sum: Fraction | None  # sum(phi_i)
    efficiency_holds: bool
    marginals: dict[str, tuple[MarginalContribution, ...]] | None
    blocked_reason_codes: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        return self.status == "valid" and self.attribution_allowed and self.values_exact is not None

    def to_dict(self, include_marginals: bool = True) -> dict[str, Any]:
        base: dict[str, Any] = {
            "status": self.status,
            "attribution_allowed": self.attribution_allowed,
            "classification": self.classification,
            "reason": self.reason,
            "blocked_reason_codes": list(self.blocked_reason_codes),
            "players": list(self.players),
            "precision": {
                "computation": "exact_fraction",
                "money_type": "Decimal",
                "display_decimals": 6,
            },
        }
        if not self.is_valid or self.values_exact is None or self.values is None or self.values_display is None:
            base.update(
                {
                    "values": None,
                    "values_display": None,
                    "values_exact": None,
                    "empty_coalition_value": None
                    if self.empty_value is None
                    else _plain_decimal_str(fraction_to_decimal(self.empty_value, quant=None)),
                    "grand_coalition_value": None
                    if self.grand_coalition_value is None
                    else _plain_decimal_str(fraction_to_decimal(self.grand_coalition_value, quant=None)),
                    "efficiency": None,
                    "marginals": None,
                }
            )
            return base

        # Detect whether each exact Fraction terminates as an exact Decimal
        def _is_exact_decimal(f: Fraction, d: Decimal) -> bool:
            return Fraction(d) == f

        base.update(
            {
                "values": {p: _plain_decimal_str(self.values[p]) for p in self.players},
                "values_display": {p: str(self.values_display[p]) for p in self.players},
                "values_exact": {
                    p: {
                        **fraction_to_dict(self.values_exact[p]),
                        "decimal_is_exact": _is_exact_decimal(self.values_exact[p], self.values[p]),
                    }
                    for p in self.players
                },
                "empty_coalition_value": _plain_decimal_str(fraction_to_decimal(self.empty_value, quant=None))
                if self.empty_value is not None
                else "0",
                "grand_coalition_value": _plain_decimal_str(fraction_to_decimal(self.grand_coalition_value, quant=None))
                if self.grand_coalition_value is not None
                else "0",
                "efficiency": {
                    "holds": self.efficiency_holds,
                    "sum_exact": fraction_to_dict(self.efficiency_sum) if self.efficiency_sum is not None else None,
                    "target_exact": fraction_to_dict(self.efficiency_target)
                    if self.efficiency_target is not None
                    else None,
                    "sum_display": str(fraction_to_decimal(self.efficiency_sum, quant=DISPLAY_QUANT))
                    if self.efficiency_sum is not None
                    else None,
                    "target_display": str(fraction_to_decimal(self.efficiency_target, quant=DISPLAY_QUANT))
                    if self.efficiency_target is not None
                    else None,
                },
            }
        )
        if include_marginals and len(self.players) > MAX_LISTED_PLAYERS:
            base["marginals"] = None
            base["marginals_omitted"] = "Too many terms to list; every share can be recomputed from the coalition table."
        elif include_marginals and self.marginals is not None:
            base["marginals"] = {p: [m.to_dict() for m in self.marginals[p]] for p in self.players}
        else:
            base["marginals"] = None
        return base


def _withheld(
    players: tuple[str, ...],
    reason: str,
    classification: str | None = None,
    blocked_reason_codes: tuple[str, ...] = (),
    empty_value: Fraction | None = None,
    grand_value: Fraction | None = None,
) -> ShapleyResult:
    return ShapleyResult(
        status="withheld",
        attribution_allowed=False,
        classification=classification,
        reason=reason,
        players=players,
        values_exact=None,
        values=None,
        values_display=None,
        empty_value=empty_value,
        grand_coalition_value=grand_value,
        efficiency_target=None,
        efficiency_sum=None,
        efficiency_holds=False,
        marginals=None,
        blocked_reason_codes=blocked_reason_codes,
    )


def compute_shapley(
    players: Sequence[str],
    coalition_values: Mapping[str, Decimal | Fraction | int | str | None],
    *,
    attribution_allowed: bool = True,
    classification: str | None = None,
    blocked_reason: str | None = None,
    blocked_reason_codes: Sequence[str] = (),
) -> ShapleyResult:
    """Compute exact Shapley values over a complete coalition table.

    Parameters
    ----------
    players:
        Event IDs in the coalition game (canonicalized to sorted order).
    coalition_values:
        Mapping from subset_key (sorted comma-joined event IDs; "" for empty set)
        to exact financial value (Decimal / Fraction / int / numeric str) or None.
    attribution_allowed:
        Validity gate from ConfluenceChecker / CaseVerdict. When False, refuses cleanly.
    classification:
        Optional verdict string ("PASS", "POLICY_ORDERED", "BLOCKED").
    """
    raw_players = list(players)
    if len(set(raw_players)) != len(raw_players):
        dups = sorted({p for p in raw_players if raw_players.count(p) > 1})
        raise AttributionError(f"duplicate players in Shapley input: {dups}")
    if len(raw_players) > MAX_PLAYERS:
        raise AttributionTooLarge(
            f"{len(raw_players)} players exceeds MAX_PLAYERS={MAX_PLAYERS} for exact Shapley computation."
        )
    ordered_players = tuple(sorted(raw_players))
    reason_codes = tuple(sorted(set(blocked_reason_codes)))

    # Normalize keys once so callers with unsorted comma keys still fail cleanly if invalid
    normalized: dict[str, Fraction | None] = {}
    player_set = set(ordered_players)
    for k, val in coalition_values.items():
        if not isinstance(k, str):
            raise AttributionError(f"coalition key must be a string, got {type(k).__name__}")
        if k == "":
            canon = ""
        else:
            parts = k.split(",")
            if len(set(parts)) != len(parts):
                raise AttributionError(f"duplicate event id in coalition key {k!r}")
            unknown = sorted(set(parts) - player_set)
            if unknown:
                raise AttributionError(f"coalition key {k!r} contains unknown players: {unknown}")
            canon = subset_key(parts)
        parsed_val = None if val is None else _to_exact_fraction(val, label=f"coalition[{canon!r}]")
        if canon in normalized and normalized[canon] != parsed_val:
            raise AttributionError(f"conflicting entries for coalition key {canon!r}")
        normalized[canon] = parsed_val

    # 1. Explicit validity gate (never leak financial totals or shares when withheld)
    if not attribution_allowed or classification == "BLOCKED":
        reason = blocked_reason or (
            "Case is BLOCKED: legal correction orders disagree and policy does not resolve them; "
            "attribution is withheld."
        )
        return _withheld(
            ordered_players,
            reason=reason,
            classification=classification or "BLOCKED",
            blocked_reason_codes=reason_codes,
            empty_value=None,
            grand_value=None,
        )

    if len(ordered_players) > MAX_LISTED_PLAYERS and all(v is not None for v in normalized.values()) \
            and len(normalized) == 2 ** len(ordered_players):
        return _large(ordered_players, normalized, classification)

    # 2. Check completeness and absence of None across all 2^n subsets
    v_map: dict[frozenset[str], Fraction] = {}
    missing: list[str] = []
    blocked_keys: list[str] = []
    for r in range(len(ordered_players) + 1):
        for s in combinations(ordered_players, r):
            k = subset_key(s)
            if k not in normalized:
                missing.append(k or "<empty>")
                continue
            raw_v = normalized[k]
            if raw_v is None:
                blocked_keys.append(k or "<empty>")
                continue
            v_map[frozenset(s)] = raw_v

    if blocked_keys:
        return _withheld(
            ordered_players,
            reason=blocked_reason
            or (
                f"Attribution withheld: {len(blocked_keys)} coalition value(s) are unavailable/BLOCKED "
                f"({', '.join(blocked_keys[:10])}{'...' if len(blocked_keys) > 10 else ''})."
            ),
            classification=classification or "BLOCKED",
            blocked_reason_codes=reason_codes,
            empty_value=None,
            grand_value=None,
        )

    if missing:
        raise AttributionError(
            f"incomplete coalition table: missing {len(missing)} subset(s): "
            f"{', '.join(missing[:10])}{'...' if len(missing) > 10 else ''}"
        )

    n = len(ordered_players)
    if n == 0:
        v0 = v_map[frozenset()]
        return ShapleyResult(
            status="valid",
            attribution_allowed=True,
            classification=classification,
            reason=None,
            players=(),
            values_exact={},
            values={},
            values_display={},
            empty_value=v0,
            grand_coalition_value=v0,
            efficiency_target=Fraction(0),
            efficiency_sum=Fraction(0),
            efficiency_holds=True,
            marginals={},
        )

    n_fact = factorial(n)
    values_exact: dict[str, Fraction] = {}
    values_dec: dict[str, Decimal] = {}
    values_disp: dict[str, Decimal] = {}
    marginals: dict[str, tuple[MarginalContribution, ...]] = {}

    for i in ordered_players:
        rest = [p for p in ordered_players if p != i]
        total = Fraction(0)
        terms: list[MarginalContribution] = []
        for r in range(len(rest) + 1):
            w_num = factorial(r) * factorial(n - r - 1)
            w = Fraction(w_num, n_fact)
            for s in combinations(rest, r):
                fs = frozenset(s)
                v_without = v_map[fs]
                v_with = v_map[fs | {i}]
                marg = v_with - v_without
                contrib = w * marg
                total += contrib
                terms.append(
                    MarginalContribution(
                        subset=s,
                        subset_key=subset_key(s),
                        value_without=v_without,
                        value_with=v_with,
                        marginal=marg,
                        weight_numerator=w.numerator,
                        weight_denominator=w.denominator,
                        weighted_contribution=contrib,
                    )
                )
        values_exact[i] = total
        values_dec[i] = fraction_to_decimal(total, quant=None)
        values_disp[i] = fraction_to_decimal(total, quant=DISPLAY_QUANT)
        marginals[i] = tuple(terms)

    v0 = v_map[frozenset()]
    v_n = v_map[frozenset(ordered_players)]
    eff_target = v_n - v0
    eff_sum = sum(values_exact.values(), Fraction(0))

    return ShapleyResult(
        status="valid",
        attribution_allowed=True,
        classification=classification,
        reason=None,
        players=ordered_players,
        values_exact=values_exact,
        values=values_dec,
        values_display=values_disp,
        empty_value=v0,
        grand_coalition_value=v_n,
        efficiency_target=eff_target,
        efficiency_sum=eff_sum,
        efficiency_holds=(eff_sum == eff_target),
        marginals=marginals,
    )


def _large(players: tuple[str, ...], values: Mapping[str, Fraction], classification: str | None) -> ShapleyResult:
    """The same formula for more than MAX_LISTED_PLAYERS players, over a complete table. Whole-number arithmetic on one
    common denominator, so it is just as exact; the individual terms are not kept."""
    n = len(players)
    bit = {p: 1 << k for k, p in enumerate(players)}
    denominator = lcm(*{f.denominator for f in values.values()})
    v = [0] * (1 << n)
    for key, f in values.items():
        v[sum(bit[p] for p in key.split(",")) if key else 0] = f.numerator * (denominator // f.denominator)
    weight = [factorial(r) * factorial(n - r - 1) for r in range(n)]
    size_weight = [weight[bin(m).count("1")] if m != (1 << n) - 1 else 0 for m in range(1 << n)]
    exact = {}
    for p in players:
        b = bit[p]
        total = sum(size_weight[m] * (v[m | b] - v[m]) for m in range(1 << n) if not m & b)
        exact[p] = Fraction(total, factorial(n) * denominator)
    empty, full = Fraction(v[0], denominator), Fraction(v[-1], denominator)
    share_sum = sum(exact.values(), Fraction(0))
    return ShapleyResult(
        status="valid", attribution_allowed=True, classification=classification, reason=None, players=players,
        values_exact=exact,
        values={p: fraction_to_decimal(x, quant=None) for p, x in exact.items()},
        values_display={p: fraction_to_decimal(x, quant=DISPLAY_QUANT) for p, x in exact.items()},
        empty_value=empty, grand_coalition_value=full, efficiency_target=full - empty, efficiency_sum=share_sum,
        efficiency_holds=share_sum == full - empty, marginals=None,
    )


def compute_shapley_from_verdict(verdict: CaseVerdict) -> ShapleyResult:
    """Compute exact Shapley values directly from a ConfluenceChecker CaseVerdict."""
    reason_codes = sorted(
        {
            sv.resolution.reason_code
            for sv in verdict.blocked_subsets
            if sv.resolution is not None and sv.resolution.reason_code
        }
    )
    blocked_reason = None
    if not verdict.attribution_allowed:
        codes_str = f" ({', '.join(reason_codes)})" if reason_codes else ""
        blocked_reason = (
            f"{len(verdict.blocked_subsets)} of {len(verdict.subsets)} subset(s) are BLOCKED"
            f"{codes_str}: orders disagree and policy does not resolve them; attribution is withheld."
        )
    return compute_shapley(
        verdict.players,
        verdict.coalition_values(),
        attribution_allowed=verdict.attribution_allowed,
        classification=verdict.classification,
        blocked_reason=blocked_reason,
        blocked_reason_codes=reason_codes,
    )


def shapley_adapter(
    players: Sequence[str],
    values: Mapping[str, Decimal | None],
) -> dict[str, Decimal]:
    """Drop-in ShapleyFn adapter compatible with replay_core.run_case.run_case / baselines.

    Returns {event_id: Decimal quantized to 6 dp} in deterministic sorted player order.
    Raises AttributionWithheldError if any coalition value is None (never emits fake values).
    """
    res = compute_shapley(players, values, attribution_allowed=True)
    if not res.is_valid or res.values_display is None:
        raise AttributionWithheldError(res.reason or "attribution withheld")
    return {p: res.values_display[p] for p in res.players}
