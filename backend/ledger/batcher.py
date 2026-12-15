"""Batch sealing, IPFS archival and blockchain anchoring.

Every BATCH_SIZE accepted records are sealed into a canonical JSON archive:
  leaves      = SHA-256(canonical record) for each record (ordered by arrival)
  merkle_root = Merkle(leaves)
  batch_hash  = SHA-256(merkle_root || previous batch_hash)     -> H_n = SHA256(Data_n || H_{n-1})
  archive     = canonical JSON file -> SHA-256 -> IPFS (CID)    -> pinned
then anchorBatch(...) is sent through Web3.py from the backend writer wallet.
If the chain or IPFS is down, batches stay queued and a background worker retries.
If the Hardhat chain was restarted (it is in-memory), archived batches are re-anchored
in order after their archive hashes are re-checked.
"""
from __future__ import annotations

import json
import threading
import time

from .. import config as C
from .. import storage
from . import ipfs
from .chain import chain, revert_reason
from .crypto import ZERO32, batch_hash, hx, merkle_root, sha256, unhx

_lock = threading.RLock()
_PENDING = C.STATE / "pending_records.json"
_listeners: list = []


def on_change(cb):
    _listeners.append(cb)


def _notify(kind: str, payload: dict):
    for cb in _listeners:
        try:
            cb(kind, payload)
        except Exception:
            pass


# ---------------------------------------------------------------- persistence
def load_ledger() -> dict:
    if C.LEDGER_JSON.exists():
        return json.loads(C.LEDGER_JSON.read_text())
    return {"deployment": None, "batches": []}


def save_ledger(led: dict) -> None:
    tmp = C.LEDGER_JSON.with_suffix(".tmp")
    tmp.write_text(json.dumps(led, indent=1))
    tmp.replace(C.LEDGER_JSON)


def _load_pending() -> list[dict]:
    return json.loads(_PENDING.read_text()) if _PENDING.exists() else []


def _save_pending(p: list[dict]) -> None:
    _PENDING.write_text(json.dumps(p))


def pending_count() -> int:
    return len(_load_pending())


# ---------------------------------------------------------------- sealing
def add_record(rec: dict) -> dict | None:
    """Queue a stored record; seals a batch when BATCH_SIZE is reached. Returns the sealed entry."""
    with _lock:
        p = _load_pending()
        p.append(storage.canonical_record(rec))
        _save_pending(p)
        if len(p) >= C.BATCH_SIZE:
            return seal()
    return None


def build_archive(batch_id: int, records: list[dict], previous: bytes) -> tuple[dict, bytes, dict]:
    leaves = [sha256(json.dumps(r, sort_keys=True, separators=(",", ":")).encode()) for r in records]
    root = merkle_root(leaves)
    bh = batch_hash(root, previous)
    archive = {
        "schema": "digital-twin-batch/1",
        "batch_id": batch_id,
        "device_id": records[0]["device_id"],
        "record_count": len(records),
        "previous_hash": hx(previous),
        "merkle_root": hx(root),
        "batch_hash": hx(bh),
        "leaf_hashes": [hx(x) for x in leaves],
        "records": records,
    }
    data = json.dumps(archive, sort_keys=True, separators=(",", ":")).encode()
    meta = {"merkle_root": hx(root), "batch_hash": hx(bh), "archive_sha256": hx(sha256(data))}
    return archive, data, meta


def seal(force: bool = False) -> dict | None:
    with _lock:
        p = _load_pending()
        if not p or (len(p) < C.BATCH_SIZE and not force):
            return None
        led = load_ledger()
        batch_id = len(led["batches"]) + 1
        previous = unhx(led["batches"][-1]["batch_hash"]) if led["batches"] else ZERO32
        records = p[: C.BATCH_SIZE] if not force else p
        archive, data, meta = build_archive(batch_id, records, previous)
        path = C.ARCHIVE / f"batch_{batch_id:06d}.json"
        path.write_bytes(data)
        cid, mode = ipfs.add(data)
        entry = {
            "batch_id": batch_id,
            "device_id": archive["device_id"],
            "record_ids": [r["record_id"] for r in records],
            "record_count": len(records),
            "first_seq": records[0]["seq"] or 0,
            "last_seq": records[-1]["seq"] or 0,
            "session_ids": sorted({r["session_id"] for r in records}),
            "previous_hash": hx(previous),
            **meta,
            "cid": cid,
            "ipfs_mode": mode,
            "archive_file": path.name,
            "sealed_at": storage.now_iso(),
            "anchored": False,
            "tx_hash": None,
            "block": None,
            "error": None,
        }
        led["batches"].append(entry)
        save_ledger(led)
        _save_pending(p[len(records):])
        storage.log_event("batch", "info", f"Batch #{batch_id} sealed ({len(records)} records) -> IPFS {cid[:16]}... [{mode}]",
                          batch_id=batch_id)
        _notify("batch_sealed", entry)
    anchor_pending()
    return entry


# ---------------------------------------------------------------- anchoring
def _sync_with_chain(led: dict) -> None:
    """Detect a restarted/redeployed chain and mark batches for re-anchoring."""
    dep = chain.deployment_id()
    latest, _ = chain.latest()
    changed = led.get("deployment") != dep
    if not changed:
        # same deployment but chain behind us (should not happen) -> re-check
        n_anchored = sum(1 for b in led["batches"] if b["anchored"])
        changed = latest < n_anchored
    if changed:
        led["deployment"] = dep
        re = 0
        for b in led["batches"]:
            onc = chain.get_batch(b["batch_id"]) if b["batch_id"] <= latest else None
            ok = bool(onc and onc["batchHash"] == b["batch_hash"])
            if b["anchored"] and not ok:
                re += 1
            b["anchored"] = ok
        save_ledger(led)
        if re:
            storage.log_event("chain", "warning",
                              f"New blockchain deployment detected - re-anchoring {re} archived batches after re-checking their hashes")


def anchor_pending() -> int:
    """Anchor all sealed-but-unanchored batches in order. Returns number anchored."""
    if not chain.online:
        return 0
    done = 0
    with _lock:
        led = load_ledger()
        try:
            _sync_with_chain(led)
        except Exception:
            return 0
        for b in led["batches"]:
            if b["anchored"]:
                continue
            # integrity gate: the archive file must still hash to what we sealed
            data = (C.ARCHIVE / b["archive_file"]).read_bytes()
            if hx(sha256(data)) != b["archive_sha256"]:
                b["error"] = "archive file modified locally - refusing to anchor"
                save_ledger(led)
                storage.log_event("integrity", "critical", f"Batch #{b['batch_id']} archive was modified - not anchored")
                break
            if b.get("ipfs_mode") != "kubo" and ipfs.kubo_online():
                cid, mode = ipfs.add(data)  # promote local-CAS archive to the real IPFS node
                b["ipfs_mode"] = mode
            try:
                r = chain.anchor(b)
                b.update(anchored=True, tx_hash=r["tx_hash"], block=r["block"], gas_used=r["gas_used"],
                         anchored_at=storage.now_iso(), error=None)
                done += 1
                storage.log_event("chain", "success",
                                  f"Batch #{b['batch_id']} anchored on-chain (block {r['block']}, tx {r['tx_hash'][:12]}...)",
                                  batch_id=b["batch_id"])
                _notify("batch_anchored", b)
            except Exception as exc:
                b["error"] = revert_reason(exc)
                storage.log_event("chain", "warning", f"Anchoring batch #{b['batch_id']} failed: {b['error']}")
                save_ledger(led)
                break
            save_ledger(led)
    return done


def worker(stop: threading.Event, interval: float = 5.0):
    while not stop.is_set():
        try:
            led = load_ledger()
            if any(not b["anchored"] for b in led["batches"]) or (led["batches"] and chain.online
                                                                   and led.get("deployment") != chain.deployment_id()):
                anchor_pending()
        except Exception:
            pass
        stop.wait(interval)
