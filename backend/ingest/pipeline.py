"""Single ingestion pipeline shared by MQTT and the USB-serial fallback.

validate schema -> registered device -> HMAC-SHA256 -> replay/freshness ->
normalize + virtual electrical values -> laptop ML inference -> CSV ->
integrity batcher (SHA-256 / Merkle / IPFS / blockchain) -> live WebSocket broadcast
"""
from __future__ import annotations

import threading
import time

from .. import config as C
from .. import electrical, storage
from ..ledger import batcher
from ..ml import predictor
from ..security import device_auth
from ..security.replay import ReplayGuard

REGISTERED_DEVICES = {C.DEVICE_ID: C.DEVICE_SECRET}
guard = ReplayGuard(C.STATE / "replay_state.json", C.FRESHNESS_TOLERANCE_S)
_lock = threading.Lock()
_broadcast = None  # set by app: callable(kind, payload)

stats = {"accepted": 0, "rejected": 0, "reject_reasons": {}, "by_transport": {}, "last_accept": None,
         "last_reject": None}
device_state = {"device_id": C.DEVICE_ID, "online": False, "last_seen": None, "boot_id": None, "seq": None,
                "transport": None, "fw": None, "rssi": None, "ip": None, "link": None, "uptime_ms": None,
                "edge_threshold": C.EDGE_THRESHOLD, "auto_toggle": None}
ready = threading.Event()        # set once first-run bootstrap (historical import) is finished
last_raw = {"telemetry": None}   # last accepted raw device message (used by the security lab replay attack)
latest = {"record": None}

RANGES = {"temp_C": (-40, 85), "humidity_pct": (0, 100), "sound": (0, 4095), "sound_avg": (0, 4095),
          "load_state": (0, 1), "label": (0, 1), "seq": (0, 2**32 - 1), "ts_ms": (0, 2**32 - 1)}


def set_broadcaster(fn):
    global _broadcast
    _broadcast = fn


def emit(kind: str, payload: dict):
    if _broadcast:
        try:
            _broadcast(kind, payload)
        except Exception:
            pass


def _reject(reason: str, category: str, msg: dict, transport: str) -> dict:
    stats["rejected"] += 1
    stats["reject_reasons"][category] = stats["reject_reasons"].get(category, 0) + 1
    stats["last_reject"] = storage.now_iso()
    ev = storage.log_event("security", "critical", f"REJECTED ({category}) via {transport}: {reason}",
                           category=category, seq=msg.get("seq"), device_id=msg.get("device_id"))
    emit("event", ev)
    return {"accepted": False, "category": category, "reason": reason}


def validate(msg: dict) -> str | None:
    for f in ("device_id", "boot_id", "seq", "ts_ms", "sound", "load_state", "label", "mac"):
        if f not in msg:
            return f"missing field {f}"
    for f, (lo, hi) in RANGES.items():
        v = msg.get(f)
        if v is None:
            continue
        try:
            if not (lo <= float(v) <= hi):
                return f"{f}={v} outside physical range [{lo}, {hi}]"
        except (TypeError, ValueError):
            return f"{f} is not numeric"
    return None


def process_telemetry(msg: dict, transport: str, dry_run: bool = False, guard_override: ReplayGuard | None = None) -> dict:
    """Returns {"accepted": bool, ...}. dry_run=True never stores anything (used by the security lab)."""
    if not ready.is_set() and not dry_run:
        return {"accepted": False, "category": "initializing", "reason": "backend is still importing historical data"}
    with _lock:
        err = validate(msg)
        if err:
            return _reject(err, "schema", msg, transport)
        secret = REGISTERED_DEVICES.get(msg["device_id"])
        if secret is None:
            return _reject(f"unknown device '{msg['device_id']}'", "unregistered_device", msg, transport)
        if not device_auth.verify(msg, secret):
            return _reject("HMAC-SHA256 mismatch - message forged or modified in transit", "bad_hmac", msg, transport)
        g = guard_override or guard
        ok, why = g.check(msg["device_id"], str(msg["boot_id"]), int(msg["seq"]), int(msg["ts_ms"]), commit=not dry_run)
        if not ok:
            return _reject(why, "replay", msg, transport)
        if dry_run:
            return {"accepted": True, "dry_run": True}

        boot = str(msg["boot_id"])
        rec = {
            "record_id": f"{boot}-{int(msg['seq']):06d}", "session_id": f"live-{boot}",
            "device_id": msg["device_id"], "boot_id": boot, "seq": int(msg["seq"]), "ts_ms": int(msg["ts_ms"]),
            "received_at": storage.now_iso(), "transport": transport, "auth": "hmac_sha256_verified",
            "temp_C": msg.get("temp_C"), "humidity_pct": msg.get("humidity_pct"),
            "sound": int(msg["sound"]), "sound_avg": int(msg.get("sound_avg") or 0),
            "load_state": int(msg["load_state"]), "label": int(msg["label"]),
            "edge_ready": msg.get("edge_ready"), "edge_flag": msg.get("edge_flag"),
            "edge_score": msg.get("edge_score"), "edge_feat": msg.get("edge_feat") or "", "fw": msg.get("fw"),
            **electrical.reading_for(int(msg["load_state"])),
        }
        if str(msg.get("fw", "")).startswith("replay"):
            rec["session_id"] = f"replay-{boot}"
        ml = predictor.score(rec)
        rec.update({k: ml.get(k) for k in ("ml_score", "ml_flag", "elec_ml_score", "elec_ml_flag")})
        storage.append_record(rec)

        stats["accepted"] += 1
        stats["by_transport"][transport] = stats["by_transport"].get(transport, 0) + 1
        stats["last_accept"] = rec["received_at"]
        prev = latest["record"]
        latest["record"] = {**rec, **ml}
        last_raw["telemetry"] = dict(msg)
        device_state.update(online=True, last_seen=time.time(), boot_id=boot, seq=rec["seq"], transport=transport,
                            fw=msg.get("fw"), uptime_ms=rec["ts_ms"])
        if msg.get("rssi") is not None:
            device_state["rssi"] = msg.get("rssi")

    # ---- events (outside the lock)
    emit("telemetry", latest["record"])
    if prev is None or prev.get("boot_id") != boot:
        emit("event", storage.log_event("device", "info", f"Device {rec['device_id']} session {boot} started via {transport}"))
    if rec.get("edge_flag") and not (prev or {}).get("edge_flag"):
        emit("event", storage.log_event("edge_ai", "warning",
                                        f"Edge AI anomaly on ESP32 (seq {rec['seq']}): |z| = {rec['edge_score']} on {rec['edge_feat']}"))
    if ml.get("ml_flag") and not (prev or {}).get("ml_flag"):
        emit("event", storage.log_event("ml", "warning",
                                        f"Laptop ML anomaly (seq {rec['seq']}): {ml.get('ml_votes')}/3 detectors, driver {ml.get('ml_why')}"))
    if ml.get("elec_ml_flag") and not (prev or {}).get("elec_ml_flag"):
        emit("event", storage.log_event("ml", "warning", f"Electrical-profile anomaly (seq {rec['seq']}): I = {rec['current_mA']} mA"))
    if rec["label"] and not (prev or {}).get("label"):
        emit("event", storage.log_event("label", "info", f"Push-button pressed: operator marked seq {rec['seq']} as abnormal"))
    if prev and prev.get("boot_id") == boot and prev.get("load_state") != rec["load_state"]:
        emit("event", storage.log_event("device", "info", f"MOSFET load switched {'ON' if rec['load_state'] else 'OFF'}"))

    sealed = batcher.add_record(rec)
    if sealed:
        storage.update_derived({rid: {"batch_id": sealed["batch_id"]} for rid in sealed["record_ids"]})
    return {"accepted": True, "record_id": rec["record_id"]}


def process_status(msg: dict, transport: str):
    device_state.update({k: msg[k] for k in ("rssi", "ip", "fw", "link", "uptime_ms", "auto_toggle", "edge_threshold")
                         if k in msg})
    state = msg.get("state")
    if state == "offline":
        device_state["online"] = False
        emit("event", storage.log_event("device", "warning", f"Device reported offline ({transport})"))
    elif state == "online":
        device_state.update(online=True, last_seen=time.time())
    emit("device", device_state)


def process_info_event(msg: dict, transport: str):
    """Unsigned informational events (button / load / edge changes). Authoritative values come from signed telemetry."""
    text = msg.get("text") or msg.get("type", "event")
    emit("event", storage.log_event("device", "info", f"[{transport}] {text}"))

link_ref = None  # MqttLink instance, set by the app (used by the security lab)
