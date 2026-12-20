"""
hash_chain.py
-------------
Member 3 -- Tamper-evident SHA-256 hash-chain layer over canonical evidence records.

Reuses `canonical_json` and `sha256_canonical` from `attribution.evidence`.
Each link commits to:
  * index          (0-based position)
  * record_type    (e.g. "coalition_table", "attribution", "evidence_artifact", ...)
  * prev_hash      ("0" * 64 for genesis, previous link's record_hash otherwise)
  * payload_sha256 (SHA-256 of canonical JSON of `payload`)
  * record_hash    (SHA-256 of canonical JSON of {index, record_type, prev_hash, payload_sha256})
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from attribution.evidence import canonical_json, sha256_canonical

GENESIS_HASH = "0" * 64
HASH_ALGORITHM = "SHA-256"


def _compute_record_hash(index: int, record_type: str, prev_hash: str, payload_sha256: str) -> str:
    return sha256_canonical(
        {
            "index": index,
            "record_type": record_type,
            "prev_hash": prev_hash,
            "payload_sha256": payload_sha256,
        }
    )


@dataclass(frozen=True)
class ChainRecord:
    index: int
    record_type: str
    prev_hash: str
    payload_sha256: str
    record_hash: str
    payload: Any

    def to_dict(self, *, include_payload: bool = False) -> dict[str, Any]:
        d: dict[str, Any] = {
            "index": self.index,
            "record_type": self.record_type,
            "prev_hash": self.prev_hash,
            "payload_sha256": self.payload_sha256,
            "record_hash": self.record_hash,
        }
        if include_payload:
            d["payload"] = self.payload
        return d


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    algorithm: str
    length: int
    head_hash: str | None
    errors: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "algorithm": self.algorithm,
            "length": self.length,
            "head_hash": self.head_hash,
            "errors": list(self.errors),
        }


class HashChain:
    """Append-only canonical SHA-256 chain of evidence records."""

    def __init__(self) -> None:
        self._records: list[ChainRecord] = []

    @property
    def records(self) -> tuple[ChainRecord, ...]:
        return tuple(self._records)

    @property
    def head_hash(self) -> str:
        return self._records[-1].record_hash if self._records else GENESIS_HASH

    def append(self, record_type: str, payload: Any) -> ChainRecord:
        idx = len(self._records)
        prev = self.head_hash
        p_hash = sha256_canonical(payload)
        r_hash = _compute_record_hash(idx, record_type, prev, p_hash)
        rec = ChainRecord(
            index=idx,
            record_type=record_type,
            prev_hash=prev,
            payload_sha256=p_hash,
            record_hash=r_hash,
            payload=payload,
        )
        self._records.append(rec)
        return rec

    def to_list(self, *, include_payload: bool = False) -> list[dict[str, Any]]:
        return [r.to_dict(include_payload=include_payload) for r in self._records]

    def to_canonical_json(self, *, include_payload: bool = False) -> str:
        return canonical_json(self.to_list(include_payload=include_payload))

    def verify(self) -> ChainVerificationResult:
        return verify_chain(self.to_list(include_payload=True))


def build_chain(items: Iterable[tuple[str, Any]]) -> HashChain:
    """Convenience constructor building a deterministic HashChain from (record_type, payload) pairs."""
    chain = HashChain()
    for record_type, payload in items:
        chain.append(record_type, payload)
    return chain


def verify_chain(
    records: Iterable[Mapping[str, Any]],
    *,
    payloads: Mapping[str, Any] | None = None,
) -> ChainVerificationResult:
    """Verify link integrity and (when payloads are embedded or supplied) content integrity.

    Detects:
      * modified payload content
      * modified payload_sha256 / record_hash
      * broken prev_hash link
      * wrong genesis prev_hash
      * deleted, inserted, or reordered records
    """
    rec_list = list(records)
    if not rec_list:
        return ChainVerificationResult(True, HASH_ALGORITHM, 0, None, ())

    errors: list[dict[str, Any]] = []
    expected_prev = GENESIS_HASH

    for pos, rec in enumerate(rec_list):
        idx = rec.get("index")
        rtype = rec.get("record_type")
        prev = rec.get("prev_hash")
        claimed_payload_hash = rec.get("payload_sha256")
        claimed_record_hash = rec.get("record_hash")

        if idx != pos:
            errors.append(
                {"position": pos, "code": "INDEX_MISMATCH", "detail": f"expected index {pos}, got {idx!r}"}
            )
        if prev != expected_prev:
            errors.append(
                {
                    "position": pos,
                    "code": "PREV_HASH_MISMATCH",
                    "detail": f"expected prev_hash {expected_prev[:12]}..., got {str(prev)[:12]}...",
                }
            )
        if "payload" in rec:
            actual_payload_hash = sha256_canonical(rec["payload"])
            if actual_payload_hash != claimed_payload_hash:
                errors.append(
                    {
                        "position": pos,
                        "code": "PAYLOAD_TAMPERED",
                        "detail": f"record {rtype!r} payload digest mismatch",
                    }
                )
        elif payloads is not None and rtype in payloads:
            actual_payload_hash = sha256_canonical(payloads[rtype])
            if actual_payload_hash != claimed_payload_hash:
                errors.append(
                    {
                        "position": pos,
                        "code": "PAYLOAD_TAMPERED",
                        "detail": f"external payload for {rtype!r} does not match payload_sha256",
                    }
                )

        if isinstance(idx, int) and isinstance(rtype, str) and isinstance(prev, str) and isinstance(claimed_payload_hash, str):
            recomputed = _compute_record_hash(idx, rtype, prev, claimed_payload_hash)
            if recomputed != claimed_record_hash:
                errors.append(
                    {
                        "position": pos,
                        "code": "RECORD_HASH_MISMATCH",
                        "detail": f"record {rtype!r} hash does not match its fields",
                    }
                )
        else:
            errors.append(
                {"position": pos, "code": "MALFORMED_RECORD", "detail": "missing required chain fields"}
            )

        expected_prev = claimed_record_hash if isinstance(claimed_record_hash, str) else ""

    head = rec_list[-1].get("record_hash") if isinstance(rec_list[-1].get("record_hash"), str) else None
    return ChainVerificationResult(len(errors) == 0, HASH_ALGORITHM, len(rec_list), head, tuple(errors))
