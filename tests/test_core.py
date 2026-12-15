"""Unit + integration tests for the security, integrity, ML and electrical layers.
Run:  python -m pytest -q
(Blockchain tests live in test/MachineHealthLedger.test.cjs -> npx hardhat test)"""
import math
import time

import pytest

from backend import config as C
from backend import electrical, storage
from backend.ledger import batcher, verify
from backend.ledger.crypto import cid_v1_raw, merkle_proof, merkle_root, sha256, verify_proof
from backend.ml.edge_port import EdgeDetector
from backend.security import device_auth
from backend.security.replay import ReplayGuard


def signed(**over):
    msg = {"device_id": C.DEVICE_ID, "boot_id": "a1b2c3d4", "seq": 1, "ts_ms": 2000, "temp_C": 19.6,
           "humidity_pct": 71.1, "sound": 402, "sound_avg": 182, "load_state": 1, "label": 0, "edge_ready": 1,
           "edge_flag": 0, "edge_score": 0.42, "edge_feat": "hum", "ina_current_mA": None, "fw": "dt-2.0"}
    msg.update(over)
    msg["mac"] = device_auth.sign(msg, C.DEVICE_SECRET)
    return msg


# ------------------------------------------------------------------ HMAC
def test_canonical_string_matches_firmware_format():
    assert device_auth.canonical_string(signed()) == \
        "v1|ESP32-MHM-001|a1b2c3d4|1|2000|19.6|71.1|402|182|1|0|1|0|0.420|hum|nan|dt-2.0"


def test_hmac_roundtrip_and_tamper_rejected():
    m = signed()
    assert device_auth.verify(m, C.DEVICE_SECRET)
    assert not device_auth.verify({**m, "temp_C": 35.0}, C.DEVICE_SECRET)
    assert not device_auth.verify(m, "wrong-secret")
    assert not device_auth.verify({**m, "mac": "00"}, C.DEVICE_SECRET)


def test_dht_failure_null_is_signed_as_nan():
    m = signed(temp_C=None, humidity_pct=None)
    assert "|nan|nan|" in device_auth.canonical_string(m)
    assert device_auth.verify(m, C.DEVICE_SECRET)


# ------------------------------------------------------------------ replay
def test_replay_guard():
    g = ReplayGuard(None, tolerance_s=30)
    t0 = 1000.0
    assert g.check("d", "boot1", 1, 1000, now=t0)[0]
    assert g.check("d", "boot1", 2, 3000, now=t0 + 2)[0]
    ok, why = g.check("d", "boot1", 2, 3000, now=t0 + 2.1)
    assert not ok and "duplicate" in why
    ok, why = g.check("d", "boot1", 3, 5000, now=t0 + 60)           # held back 56 s
    assert not ok and "stale" in why
    assert g.check("d", "boot2", 1, 900, now=t0 + 70)[0]             # device rebooted
    ok, why = g.check("d", "boot1", 99, 9000, now=t0 + 71)           # old boot session
    assert not ok and "stale boot" in why


# ------------------------------------------------------------------ crypto
def test_merkle_proofs_all_leaves():
    for n in (1, 2, 3, 7, 10):
        leaves = [sha256(bytes([i])) for i in range(n)]
        root = merkle_root(leaves)
        for i in range(n):
            assert verify_proof(leaves[i], merkle_proof(leaves, i), root)
        assert not verify_proof(sha256(b"x"), merkle_proof(leaves, 0), root)


def test_cid_is_cidv1_raw_sha256():
    cid = cid_v1_raw(b"hello")
    assert cid.startswith("bafkrei") and len(cid) == 59


# ------------------------------------------------------------------ electrical
@pytest.mark.parametrize("r,i,p", [(10000, 0.32, 1.06), (6000, 0.53, 1.74), (2000, 1.48, 4.88), (1000, 2.70, 8.87)])
def test_virtual_pot_matches_design_table(r, i, p):
    e = electrical.compute(1, r)
    assert round(e["current_mA"], 2) == i
    assert abs(e["power_mW"] - p) < 0.03
    assert e["electrical_source"] == "backend_virtual"
    assert electrical.compute(0, r)["current_mA"] == 0


def test_virtual_fault_raises_current():
    assert electrical.compute(1, 6000, fault=1)["current_mA"] > 14


# ------------------------------------------------------------------ edge AI
def test_edge_detector_flags_saturation_and_does_not_learn_it():
    d = EdgeDetector()
    for i in range(30):
        d.evaluate(i // 10 % 2, 19.6 + 0.05 * (i % 3), 68.0 + 0.2 * (i % 4), 5, 0)
    ready, flag, score, feat = d.evaluate(0, 19.7, 68.3, 5, 0)
    assert ready and not flag
    for _ in range(20):
        ready, flag, score, feat = d.evaluate(0, 20.5, 100.0, 5, 0)
    assert flag and feat in ("hum", "temp")      # still flagged after 20 readings: not learned as normal


def test_edge_detector_sensor_failure_is_anomaly():
    assert EdgeDetector().evaluate(0, float("nan"), None, 0, 0)[1] == 1


# ------------------------------------------------------------------ integrity (CSV -> Merkle -> archive -> IPFS)
def _rec(i):
    return {"record_id": f"t-{i:04d}", "session_id": "test", "device_id": C.DEVICE_ID, "boot_id": "t", "seq": i,
            "ts_ms": i * 2000, "received_at": "2026-12-07T00:00:00Z", "transport": "test", "auth": "hmac_sha256_verified",
            "temp_C": 20.0 + i / 10, "humidity_pct": 60.0, "sound": i, "sound_avg": 0, "load_state": i % 2, "label": 0,
            "edge_ready": 1, "edge_flag": 0, "edge_score": 0.5, "edge_feat": "hum", "fw": "t",
            **electrical.compute(i % 2, 5000)}


def test_batching_and_verification_detects_edit_and_delete(sandbox):
    for i in range(1, 26):
        r = _rec(i)
        storage.append_record(r)
        batcher.add_record(r)
    led = batcher.load_ledger()
    assert len(led["batches"]) == 2 and batcher.pending_count() == 5
    assert led["batches"][1]["previous_hash"] == led["batches"][0]["batch_hash"]
    rep = verify.verify_all(include_onchain=False)
    assert rep["summary"]["verdict"] == "INTACT" and rep["summary"]["ok"] == 2

    rows = storage.read_rows()
    rows[12]["humidity_pct"] = "55.5"            # record t-0013 lives in batch 2
    storage.rewrite_rows(rows)
    rep = verify.verify_all(include_onchain=False)
    bad = [b for b in rep["batches"] if b["status"] == "FAIL"]
    assert rep["summary"]["verdict"] == "TAMPERING DETECTED" and [b["batch_id"] for b in bad] == [2]
    assert bad[0]["tampered"][0]["fields"]["humidity_pct"] == {"anchored": 60.0, "now": 55.5}

    storage.rewrite_rows([r for r in storage.read_rows() if r["record_id"] != "t-0003"])
    rep = verify.verify_all(include_onchain=False)
    assert rep["summary"]["failed"] == 2


def test_record_proof(sandbox):
    for i in range(1, 11):
        r = _rec(i)
        storage.append_record(r)
        batcher.add_record(r)
    p = verify.prove_record("t-0004")
    assert p["batch_id"] == 1 and p["local_valid"] is True


# ------------------------------------------------------------------ pipeline security (dry-run: nothing stored)
def test_pipeline_rejections(sandbox):
    from backend.ingest import pipeline
    g = ReplayGuard(None)
    now_ms = 5000
    ok = pipeline.process_telemetry(signed(ts_ms=now_ms), "test", dry_run=True, guard_override=g)
    assert ok["accepted"]
    g.check(C.DEVICE_ID, "a1b2c3d4", 1, now_ms)  # commit seq 1
    assert pipeline.process_telemetry(signed(ts_ms=now_ms), "test", dry_run=True, guard_override=g)["category"] == "replay"
    forged = {**signed(seq=2, ts_ms=7000), "temp_C": 50.0}
    assert pipeline.process_telemetry(forged, "test", dry_run=True, guard_override=g)["category"] == "bad_hmac"
    rogue = signed(device_id="ROGUE-1")
    assert pipeline.process_telemetry(rogue, "test", dry_run=True, guard_override=g)["category"] == "unregistered_device"
    assert pipeline.process_telemetry(signed(humidity_pct=180.0), "test", dry_run=True, guard_override=g)["category"] == "schema"
