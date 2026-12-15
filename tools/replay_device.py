"""Replay device - a *virtual ESP32* that re-plays a REAL recorded session over MQTT.

Use it to demonstrate the whole chain without the board (or alongside it). It behaves like
the firmware: fresh random boot_id, increasing seq, uptime ts_ms, the same Edge AI algorithm
(Python replica), HMAC-SHA256 signing, status/LWT messages, and it obeys SIGNED commands on
machine/<id>/config (load on/off). Records are tagged fw="replay-sim" and session "replay-<boot>",
so they are never confused with live hardware data.

    python -m tools.replay_device                       (session_02, real-time 2 s/reading)
    python -m tools.replay_device --session session_01_baseline --speed 4 --loop
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import config as C  # noqa: E402
from backend.ml.edge_port import EdgeDetector  # noqa: E402
from backend.security import device_auth  # noqa: E402
from tools.import_capture import parse  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="session_02_humidity_event")
    ap.add_argument("--speed", type=float, default=1.0, help="time acceleration (1 = real 2 s cadence)")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--count", type=int, default=0, help="stop after N readings (0 = whole session)")
    a = ap.parse_args()

    meta = json.loads((C.DATA / "sessions.json").read_text())[a.session]
    readings, _ = parse(C.ROOT / meta["source"])
    boot = secrets.token_hex(4)
    det = EdgeDetector()
    st = {"load_override": None, "last_cmd": 0, "auto": True}

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"replay-device-{boot}")
    if C.MQTT_USER:
        cli.username_pw_set(C.MQTT_USER, C.MQTT_PASS)
    cli.will_set(C.topic("status"), json.dumps({"device_id": C.DEVICE_ID, "state": "offline", "link": "replay"}), qos=1, retain=True)

    def on_message(c, u, m):
        cmd = json.loads(m.payload)
        good = hmac.compare_digest(cmd.get("mac", ""), hmac.new(C.DEVICE_SECRET.encode(), device_auth.command_string(cmd).encode(),
                                                               hashlib.sha256).hexdigest())
        if not good or cmd.get("boot_id") != boot or int(cmd.get("cmd_seq", 0)) <= st["last_cmd"]:
            print(f"[replay-device] REJECTED command {cmd.get('action')} (bad MAC / stale)")
            return
        st["last_cmd"] = int(cmd["cmd_seq"])
        act = cmd["action"]
        if act in ("load_on", "load_off"):
            st["load_override"], st["auto"] = (1 if act == "load_on" else 0), False
        elif act == "auto_on":
            st["load_override"], st["auto"] = None, True
        elif act == "recalibrate":
            det.reset()
        print(f"[replay-device] command accepted: {act}")
        c.publish(C.topic("status"), json.dumps({"device_id": C.DEVICE_ID, "state": "online", "link": "replay",
                                                 "fw": "replay-sim/2.0", "ack": act, "auto_toggle": st["auto"]}), qos=1)

    cli.on_message = on_message
    cli.connect(C.MQTT_HOST, C.MQTT_PORT, keepalive=20)
    cli.subscribe(C.topic("config"), qos=1)
    cli.loop_start()
    cli.publish(C.topic("status"), json.dumps({"device_id": C.DEVICE_ID, "state": "online", "link": "replay",
                                               "fw": "replay-sim/2.0", "ip": "virtual", "auto_toggle": True}), qos=1, retain=True)
    print(f"[replay-device] boot {boot}: replaying {len(readings)} real readings from {a.session} at x{a.speed}")

    t0, seq, sent = time.time(), 0, 0
    try:
        while True:
            for d in readings:
                seq += 1
                load = d.get("load_state", 0) if st["load_override"] is None else st["load_override"]
                ready, flag, score, feat = det.evaluate(load, d["temp"], d["hum"], int(d["sound"]), int(d.get("label", 0)))
                msg = {"device_id": C.DEVICE_ID, "boot_id": boot, "seq": seq, "ts_ms": int((time.time() - t0) * 1000) + 500,
                       "temp_C": d["temp"], "humidity_pct": d["hum"], "sound": int(d["sound"]), "sound_avg": int(d["sound_avg"]),
                       "load_state": int(load), "label": int(d.get("label", 0)), "edge_ready": ready, "edge_flag": flag,
                       "edge_score": score, "edge_feat": feat, "ina_current_mA": None, "fw": "replay-sim/2.0", "link": "replay"}
                msg["mac"] = device_auth.sign(msg, C.DEVICE_SECRET)
                cli.publish(C.topic("telemetry"), json.dumps(msg, separators=(",", ":")), qos=1)
                sent += 1
                print(f"[replay-device] seq {seq:4d} T={d['temp']:5.1f} RH={d['hum']:5.1f} sound={int(d['sound']):4d} "
                      f"load={load} edge={'ANOMALY' if flag else ('ok' if ready else 'calibrating')} |z|={score}")
                if a.count and sent >= a.count:
                    raise KeyboardInterrupt
                time.sleep(2.016 / a.speed)
            if not a.loop:
                break
    except KeyboardInterrupt:
        pass
    cli.publish(C.topic("status"), json.dumps({"device_id": C.DEVICE_ID, "state": "offline", "link": "replay"}), qos=1, retain=True)
    time.sleep(0.3)
    cli.loop_stop()


if __name__ == "__main__":
    main()
