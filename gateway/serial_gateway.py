"""USB-Serial -> MQTT gateway (the backup link between the ESP32 and the laptop).

The ESP32 always signs its telemetry with HMAC-SHA256. When its own Wi-Fi/MQTT link is
not available it prints each signed message on USB serial as a line starting with "TLM ".
This gateway forwards those lines to the same MQTT topic the ESP32 would use
(machine/<id>/telemetry), so the backend receives them through the normal MQTT pipeline.
If the broker is down, it falls back to HTTP POST /api/ingest (same pipeline, same checks).
Signed downlink commands published on machine/<id>/config are written back to serial.

    python -m gateway.serial_gateway            (auto-detects the ESP32 COM port)
    python -m gateway.serial_gateway --port COM5
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import requests
import serial
from serial.tools import list_ports

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import config as C  # noqa: E402

USB_HINTS = ("CP210", "CH340", "CH910", "USB-SERIAL", "USB SERIAL", "SILICON LABS", "WCH", "FTDI", "UART")


def find_port() -> str | None:
    ports = list(list_ports.comports())
    for p in ports:
        desc = f"{p.description} {p.manufacturer or ''} {p.hwid}".upper()
        if any(h in desc for h in USB_HINTS):
            return p.device
    return ports[0].device if ports else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="serial port, e.g. COM5 or /dev/ttyUSB0 (auto-detect if omitted)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--quiet", action="store_true", help="do not echo ESP32 debug lines")
    a = ap.parse_args()

    port = a.port or find_port()
    if not port:
        print("[gateway] No serial port found. Plug in the ESP32 (USB data cable) and check Device Manager > Ports.")
        sys.exit(1)
    print(f"[gateway] opening {port} @ {a.baud} baud")
    ser = serial.Serial(port, a.baud, timeout=1)
    ser_lock = threading.Lock()

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"serial-gateway-{int(time.time())}")
    if C.MQTT_USER:
        cli.username_pw_set(C.MQTT_USER, C.MQTT_PASS)
    state = {"mqtt": False}

    def on_connect(c, u, f, rc, p=None):
        state["mqtt"] = True
        c.subscribe(C.topic("config"), qos=1)
        print(f"[gateway] MQTT connected {C.MQTT_HOST}:{C.MQTT_PORT}; listening for commands on {C.topic('config')}")

    def on_disconnect(c, u, f, rc, p=None):
        state["mqtt"] = False

    def on_message(c, u, m):
        line = m.payload.decode().strip()
        with ser_lock:
            ser.write((line + "\n").encode())
        print(f"[gateway] -> ESP32 command {json.loads(line).get('action')}")

    cli.on_connect, cli.on_disconnect, cli.on_message = on_connect, on_disconnect, on_message
    cli.reconnect_delay_set(1, 10)
    cli.connect_async(C.MQTT_HOST, C.MQTT_PORT, keepalive=20)
    cli.loop_start()

    fwd = 0
    while True:
        try:
            raw = ser.readline()
        except serial.SerialException as e:
            print(f"[gateway] serial error: {e} - retrying in 2 s")
            time.sleep(2)
            continue
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace").strip()
        for prefix, kind in (("TLM ", "telemetry"), ("STS ", "status"), ("EVT ", "events")):
            if line.startswith(prefix):
                try:
                    msg = json.loads(line[len(prefix):])
                except json.JSONDecodeError:
                    print(f"[gateway] corrupted {kind} line dropped")
                    break
                msg["link"] = "serial"
                if state["mqtt"]:
                    cli.publish(C.topic(kind), json.dumps(msg, separators=(",", ":")), qos=1)
                elif kind == "telemetry":
                    try:
                        requests.post(f"http://{C.API_HOST}:{C.API_PORT}/api/ingest", json=msg, timeout=3)
                    except Exception:
                        print("[gateway] broker AND backend unreachable - reading dropped")
                if kind == "telemetry":
                    fwd += 1
                    if not a.quiet:
                        print(f"[gateway] seq {msg.get('seq'):>5}  T={msg.get('temp_C')}  RH={msg.get('humidity_pct')}  "
                              f"sound={msg.get('sound')}  load={msg.get('load_state')}  edge={msg.get('edge_flag')}"
                              f"  -> {'MQTT' if state['mqtt'] else 'HTTP'}  ({fwd} forwarded)")
                break
        else:
            if not a.quiet and line:
                print(f"[esp32] {line}")


if __name__ == "__main__":
    main()
