"""Phase 7 tests: Canonical SHA-256 hash-chain layer and tamper detection."""
import copy

from attribution.hash_chain import GENESIS_HASH, build_chain, verify_chain


def test_hash_chain_links_and_verifies():
    items = [
        ("coalition_table", {"rows": [{"id": "", "v": "0"}, {"id": "e1", "v": "10"}]}),
        ("attribution", {"status": "valid", "values": {"e1": "10"}}),
        ("evidence", {"case_id": "RSC-2026-00001"}),
    ]
    c1 = build_chain(items)
    c2 = build_chain(items)
    assert c1.head_hash == c2.head_hash
    assert c1.records[0].prev_hash == GENESIS_HASH
    assert c1.records[1].prev_hash == c1.records[0].record_hash
    assert c1.records[2].prev_hash == c1.records[1].record_hash
    assert c1.verify().valid is True
    assert c1.verify().length == 3
    assert c1.verify().head_hash == c1.head_hash


def test_hash_chain_detects_payload_tampering():
    chain = build_chain([("a", {"amount": "100.00"}), ("b", {"amount": "50.00"})])
    records = chain.to_list(include_payload=True)
    records[0]["payload"]["amount"] = "100.01"  # 1-cent tamper
    res = verify_chain(records)
    assert res.valid is False
    assert any(e["code"] == "PAYLOAD_TAMPERED" for e in res.errors)


def test_hash_chain_detects_link_deletion_and_reordering():
    chain = build_chain([("a", {"x": 1}), ("b", {"x": 2}), ("c", {"x": 3})])
    records = chain.to_list(include_payload=True)

    # Delete middle link
    deleted = [records[0], records[2]]
    res_del = verify_chain(deleted)
    assert res_del.valid is False
    assert any(e["code"] in ("INDEX_MISMATCH", "PREV_HASH_MISMATCH") for e in res_del.errors)

    # Reorder links
    reordered = [records[1], records[0], records[2]]
    res_ord = verify_chain(reordered)
    assert res_ord.valid is False
    assert any(e["code"] == "PREV_HASH_MISMATCH" for e in res_ord.errors)

    # Tamper record_hash directly
    bad_hash = copy.deepcopy(records)
    bad_hash[1]["record_hash"] = "f" * 64
    res_hash = verify_chain(bad_hash)
    assert res_hash.valid is False
    assert any(e["code"] == "RECORD_HASH_MISMATCH" for e in res_hash.errors)


def test_verify_chain_with_external_payloads():
    payloads = {"coalition_table": {"k": "v"}, "attribution": {"phi": "5"}}
    chain = build_chain(list(payloads.items()))
    recs = chain.to_list(include_payload=False)
    assert verify_chain(recs, payloads=payloads).valid is True
    tampered = dict(payloads, attribution={"phi": "6"})
    assert verify_chain(recs, payloads=tampered).valid is False
