"""End-to-end integrity verification of the off-chain dataset against IPFS and the blockchain.

For every anchored batch it checks, independently:
  1. CSV       - the records currently in readings.csv re-hash to the anchored Merkle root
                 (pinpoints the exact record + field that changed, or deleted records)
  2. archive   - the local archive file still hashes to archiveSha256
  3. IPFS      - the content behind the CID hashes to archiveSha256 and re-derives the same CID
  4. on-chain  - getBatch() matches, batchHash == SHA256(root || prev), prev links to batch n-1
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config as C
from .. import storage
from . import ipfs
from .batcher import load_ledger
from .chain import chain
from .crypto import batch_hash, cid_v1_raw, hx, merkle_proof, merkle_root, sha256, unhx


def _leaf(rec: dict) -> bytes:
    return sha256(json.dumps(rec, sort_keys=True, separators=(",", ":")).encode())


def verify_all(csv_path: Path | None = None, include_onchain: bool = True) -> dict:
    led = load_ledger()
    rows = {r["record_id"]: r for r in storage.read_rows(csv_path)}
    on = include_onchain and chain.online
    results, prev_hash = [], hx(b"\x00" * 32)
    summary = {"batches": 0, "ok": 0, "failed": 0, "unanchored": 0, "records_checked": 0, "tampered_records": 0}

    for b in led["batches"]:
        summary["batches"] += 1
        res = {"batch_id": b["batch_id"], "cid": b["cid"], "record_count": b["record_count"], "checks": {},
               "problems": [], "tampered": []}
        arch_bytes = (C.ARCHIVE / b["archive_file"]).read_bytes() if (C.ARCHIVE / b["archive_file"]).exists() else None
        archive = json.loads(arch_bytes) if arch_bytes else None

        # 1. CSV records vs anchored Merkle root
        current = []
        for i, rid in enumerate(b["record_ids"]):
            row = rows.get(rid)
            summary["records_checked"] += 1
            if row is None:
                res["tampered"].append({"record_id": rid, "change": "record deleted from CSV"})
                continue
            rec = storage.canonical_record(row)
            current.append(rec)
            if archive:
                orig = archive["records"][i]
                diffs = {k: {"anchored": orig.get(k), "now": rec.get(k)} for k in orig if orig.get(k) != rec.get(k)}
                if diffs:
                    res["tampered"].append({"record_id": rid, "seq": orig.get("seq"), "session_id": orig.get("session_id"),
                                            "fields": diffs})
        csv_root = hx(merkle_root([_leaf(r) for r in current])) if len(current) == len(b["record_ids"]) else None
        res["checks"]["csv_merkle_root"] = csv_root == b["merkle_root"]
        summary["tampered_records"] += len(res["tampered"])

        # 2. local archive file
        res["checks"]["archive_sha256"] = bool(arch_bytes) and hx(sha256(arch_bytes)) == b["archive_sha256"]

        # 3. IPFS content
        content, mode = ipfs.cat(b["cid"])
        res["ipfs_mode"] = mode
        res["checks"]["ipfs_content"] = bool(content) and hx(sha256(content)) == b["archive_sha256"] \
            and cid_v1_raw(content) == b["cid"]

        # hash-chain link (off-chain view)
        res["checks"]["hash_chain_link"] = (b["previous_hash"] == prev_hash and
                                            hx(batch_hash(unhx(b["merkle_root"]), unhx(b["previous_hash"]))) == b["batch_hash"])
        prev_hash = b["batch_hash"]

        # 4. on-chain commitment
        if not b.get("anchored"):
            summary["unanchored"] += 1
            res["checks"]["on_chain"] = None
        elif on:
            onc = chain.get_batch(b["batch_id"])
            res["onchain"] = onc
            res["checks"]["on_chain"] = bool(onc) and all([
                onc["merkleRoot"] == b["merkle_root"], onc["batchHash"] == b["batch_hash"],
                onc["previousHash"] == b["previous_hash"], onc["archiveSha256"] == b["archive_sha256"],
                onc["ipfsCid"] == b["cid"], onc["recordCount"] == b["record_count"],
            ])
        else:
            res["checks"]["on_chain"] = None

        bad = [k for k, v in res["checks"].items() if v is False]
        for k in bad:
            res["problems"].append({
                "csv_merkle_root": "CSV records no longer match the anchored Merkle root",
                "archive_sha256": "local archive file was modified or is missing",
                "ipfs_content": "IPFS content missing or does not match the anchored hash/CID",
                "hash_chain_link": "batch hash chain is broken",
                "on_chain": "on-chain commitment differs from local ledger",
            }[k])
        res["status"] = "FAIL" if bad else ("PENDING" if res["checks"]["on_chain"] is None and not b.get("anchored") else "OK")
        summary["failed" if bad else "ok"] += 1
        results.append(res)

    anchored_ids = {rid for b in led["batches"] for rid in b["record_ids"]}
    summary["records_not_yet_batched"] = sum(1 for rid in rows if rid not in anchored_ids)
    summary["chain_online"] = on
    summary["verdict"] = "INTACT" if summary["failed"] == 0 else "TAMPERING DETECTED"
    return {"summary": summary, "batches": results, "verified_at": storage.now_iso()}


def prove_record(record_id: str) -> dict:
    """Merkle proof for one CSV record, checked locally AND by the smart contract (verifyRecord)."""
    led = load_ledger()
    row = next((r for r in storage.read_rows() if r["record_id"] == record_id), None)
    if row is None:
        return {"ok": False, "error": "record not found in CSV"}
    for b in led["batches"]:
        if record_id in b["record_ids"]:
            idx = b["record_ids"].index(record_id)
            archive = json.loads((C.ARCHIVE / b["archive_file"]).read_bytes())
            leaves = [unhx(h) for h in archive["leaf_hashes"]]
            leaf_now = _leaf(storage.canonical_record(row))
            proof = merkle_proof(leaves, idx)
            local_ok = leaf_now == leaves[idx] and hx(merkle_root(leaves)) == b["merkle_root"]
            onchain_ok = chain.verify_record(b["batch_id"], leaf_now, proof) if (b.get("anchored") and chain.online) else None
            return {"ok": True, "record_id": record_id, "batch_id": b["batch_id"], "index": idx,
                    "leaf": hx(leaf_now), "proof": [hx(p) for p in proof], "merkle_root": b["merkle_root"],
                    "local_valid": local_ok, "onchain_valid": onchain_ok, "tx_hash": b.get("tx_hash")}
    return {"ok": True, "record_id": record_id, "batch_id": None, "local_valid": None, "onchain_valid": None,
            "note": "record is not in a sealed batch yet"}
