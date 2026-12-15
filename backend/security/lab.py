"""Security lab - the five Assignment-03 attack scenarios, executed against the running system.

 1. Modify a historical CSV record          -> integrity verification fails (pinpoints record+field)
 2. Re-send an old (captured) MQTT message   -> replay rejected
 3. Send a message with an incorrect HMAC    -> authentication rejected
 4. Anchor from an unauthorized wallet       -> smart contract reverts
 5. Change the previous-batch hash           -> smart contract reverts
Attacks 1 works on a *copy* of the dataset, so the real data is never damaged.
Attacks 2-3 go through the real MQTT broker when it is up (true end-to-end), else through the pipeline in dry-run.
"""
from __future__ import annotations

import copy
import json
import os
import secrets
import shutil
import tempfile
import time
from pathlib import Path

from .. import config as C
from .. import storage
from ..ingest import pipeline
from ..ledger import batcher, verify
from ..ledger.chain import chain, revert_reason
from ..ledger.crypto import batch_hash, hx, sha256, unhx
from . import device_auth
from .replay import ReplayGuard


def _result(n, name, expected, passed, evidence, path):
    return {"id": n, "attack": name, "expected": expected, "passed": bool(passed), "evidence": evidence, "path": path}


def _sample_message() -> tuple[dict, str]:
    """A genuine signed telemetry message: the last one the ESP32 actually sent, if any."""
    if pipeline.last_raw["telemetry"]:
        return copy.deepcopy(pipeline.last_raw["telemetry"]), "last genuine ESP32 message"
    msg = {"device_id": C.DEVICE_ID, "boot_id": "lab" + secrets.token_hex(3), "seq": 1, "ts_ms": 1000,
           "temp_C": 21.0, "humidity_pct": 60.0, "sound": 10, "sound_avg": 2, "load_state": 0, "label": 0,
           "edge_ready": 0, "edge_flag": 0, "edge_score": 0.0, "edge_feat": "", "ina_current_mA": None, "fw": "lab"}
    msg["mac"] = device_auth.sign(msg, C.DEVICE_SECRET)
    return msg, "synthetic signed message (no live device yet)"


def attack_csv_tamper() -> dict:
    led = batcher.load_ledger()
    anchored = [b for b in led["batches"] if b.get("anchored")] or led["batches"]
    if not anchored:
        return _result(1, "Modify a historical CSV record", "integrity verification fails", False,
                       "no sealed batches yet", "-")
    target_batch = anchored[len(anchored) // 2]
    rid = target_batch["record_ids"][3 % len(target_batch["record_ids"])]
    tmp = Path(tempfile.mkdtemp()) / "readings_tampered.csv"
    shutil.copy(C.READINGS_CSV, tmp)
    rows = storage.read_rows(tmp)
    for r in rows:
        if r["record_id"] == rid:
            old = r["humidity_pct"]
            r["humidity_pct"] = str(round(float(old or 0) - 7.5, 1))
            new = r["humidity_pct"]
    storage.rewrite_rows(rows, tmp)
    rep = verify.verify_all(csv_path=tmp)
    bad = [b for b in rep["batches"] if b["status"] == "FAIL"]
    shutil.rmtree(tmp.parent, ignore_errors=True)
    hit = bad and bad[0]["batch_id"] == target_batch["batch_id"] and bad[0]["tampered"]
    ev = (f"Changed humidity of record {rid} from {old} to {new} in a copy of readings.csv. "
          f"Verifier verdict: {rep['summary']['verdict']}; batch #{bad[0]['batch_id'] if bad else '-'} fails "
          f"(CSV Merkle root != anchored root) and the diff pinpoints field "
          f"{list(bad[0]['tampered'][0]['fields']) if hit else '-'}.")
    return _result(1, "Modify a historical CSV record", "integrity verification fails", hit and len(bad) == 1, ev,
                   "CSV -> SHA-256 leaves -> Merkle root vs on-chain")


def attack_replay() -> dict:
    msg, src = _sample_message()
    if src.startswith("last genuine") and pipeline.link_ref and pipeline.link_ref.connected:
        res = pipeline.link_ref.publish_and_wait(C.topic("telemetry"), msg,
                                                 lambda m: m.get("seq") == msg["seq"] and m.get("mac") == msg["mac"])
        path = "attacker -> MQTT broker -> backend subscriber -> pipeline"
    else:
        g = ReplayGuard(None, C.FRESHNESS_TOLERANCE_S)
        pipeline.process_telemetry(msg, "lab", dry_run=True, guard_override=g)
        res = pipeline.process_telemetry(msg, "lab", dry_run=True, guard_override=g)
        path = "pipeline (dry-run, isolated replay state)"
    passed = bool(res) and not res["accepted"] and res["category"] == "replay"
    return _result(2, "Resubmit an old MQTT message", "replay rejected", passed,
                   f"Re-sent {src} (seq {msg['seq']}, valid HMAC). Backend: "
                   f"{'REJECTED - ' + res['reason'] if res and not res['accepted'] else res}", path)


def attack_bad_hmac() -> dict:
    msg, src = _sample_message()
    forged = dict(msg, temp_C=round(float(msg.get("temp_C") or 20) + 15.0, 1), seq=int(msg["seq"]) + 100000)
    if pipeline.link_ref and pipeline.link_ref.connected:
        res = pipeline.link_ref.publish_and_wait(C.topic("telemetry"), forged, lambda m: m.get("seq") == forged["seq"])
        path = "attacker -> MQTT broker -> backend subscriber -> pipeline"
    else:
        res = pipeline.process_telemetry(forged, "lab", dry_run=True, guard_override=ReplayGuard(None))
        path = "pipeline (dry-run)"
    passed = bool(res) and not res["accepted"] and res["category"] == "bad_hmac"
    return _result(3, "Send an incorrect HMAC", "authentication rejected", passed,
                   f"Took {src}, raised temp_C by +15 °C and kept the original MAC. Backend: "
                   f"{'REJECTED - ' + res['reason'] if res and not res['accepted'] else res}", path)


def _next_entry(previous_hash: str | None = None) -> dict:
    latest, last_hash = chain.latest()
    root = sha256(b"attacker-root-" + secrets.token_bytes(8))
    prev = unhx(previous_hash) if previous_hash else unhx(last_hash)
    return {"batch_id": latest + 1, "device_id": C.DEVICE_ID, "merkle_root": hx(root), "previous_hash": hx(prev),
            "batch_hash": hx(batch_hash(root, prev)), "archive_sha256": hx(sha256(b"fake archive")),
            "cid": "bafkreiattackerfakecid", "record_count": 10, "first_seq": 1, "last_seq": 10}


def attack_unauthorized_wallet() -> dict:
    if not chain.online:
        return _result(4, "Submit transaction using unauthorized wallet", "smart contract rejects", False,
                       "blockchain offline - start the Hardhat node", "-")
    attacker = chain.accounts()[7]
    try:
        chain.anchor(_next_entry(), sender=attacker)
        return _result(4, "Submit transaction using unauthorized wallet", "smart contract rejects", False,
                       "transaction was ACCEPTED (access control broken!)", "Web3.py -> Solidity")
    except Exception as e:
        reason = revert_reason(e)
        return _result(4, "Submit transaction using unauthorized wallet", "smart contract rejects",
                       "Not authorized writer" in reason,
                       f"anchorBatch() sent from Hardhat account #7 {attacker[:10]}... reverted: '{reason}'",
                       "Web3.py -> Hardhat node -> MachineHealthLedger.onlyWriter")


def attack_prev_hash() -> dict:
    if not chain.online:
        return _result(5, "Change previous batch hash", "smart contract rejects", False,
                       "blockchain offline - start the Hardhat node", "-")
    forged_prev = hx(sha256(b"rewritten history"))
    try:
        chain.anchor(_next_entry(previous_hash=forged_prev))
        return _result(5, "Change previous batch hash", "smart contract rejects", False,
                       "transaction was ACCEPTED (hash chain broken!)", "Web3.py -> Solidity")
    except Exception as e:
        reason = revert_reason(e)
        _, last = chain.latest()
        return _result(5, "Change previous batch hash", "smart contract rejects", "Previous hash mismatch" in reason,
                       f"Authorized writer submitted batch with previousHash {forged_prev[:14]}... instead of the chain head "
                       f"{last[:14]}... -> reverted: '{reason}'",
                       "Web3.py -> Hardhat node -> MachineHealthLedger.anchorBatch")


def run_all() -> dict:
    t0 = time.time()
    results = []
    for fn in (attack_csv_tamper, attack_replay, attack_bad_hmac, attack_unauthorized_wallet, attack_prev_hash):
        try:
            results.append(fn())
        except Exception as e:
            results.append(_result(len(results) + 1, fn.__name__, "-", False, f"error: {e}", "-"))
    out = {"ran_at": storage.now_iso(), "duration_s": round(time.time() - t0, 2),
           "passed": sum(r["passed"] for r in results), "total": len(results), "results": results}
    (C.SECURITY_DIR / "security_tests.json").write_text(json.dumps(out, indent=2))
    storage.log_event("security_lab", "info", f"Security lab finished: {out['passed']}/{out['total']} attacks blocked/detected")
    return out
