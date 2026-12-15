"""Python MQTT subscriber (paho-mqtt) feeding the FastAPI ingestion pipeline,
and publisher for signed downlink commands on machine/<id>/config."""
from __future__ import annotations

import json
import threading
import time

import paho.mqtt.client as mqtt

from .. import config as C
from .. import storage
from . import pipeline


class MqttLink:
    def __init__(self):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"twin-backend-{int(time.time())}")
        if C.MQTT_USER:
            self.client.username_pw_set(C.MQTT_USER, C.MQTT_PASS)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.connected = False
        self.broker = f"{C.MQTT_HOST}:{C.MQTT_PORT}"
        self.received = 0
        self.lab_waiters: list = []

    def start(self):
        self.client.reconnect_delay_set(1, 10)
        try:
            self.client.connect_async(C.MQTT_HOST, C.MQTT_PORT, keepalive=20)
        except Exception:
            pass
        self.client.loop_start()

    def stop(self):
        self.client.loop_stop()
        try:
            self.client.disconnect()
        except Exception:
            pass

    def _on_connect(self, client, userdata, flags, rc, props=None):
        self.connected = not rc.is_failure if hasattr(rc, "is_failure") else rc == 0
        if self.connected:
            client.subscribe([("machine/+/telemetry", 1), ("machine/+/status", 1), ("machine/+/events", 0),
                              ("machine/+/edge", 0)])
            storage.log_event("mqtt", "success", f"Backend subscribed to MQTT broker {self.broker}")
            pipeline.emit("health", {"mqtt": True})

    def _on_disconnect(self, client, userdata, flags, rc, props=None):
        if self.connected:
            storage.log_event("mqtt", "warning", "Backend lost the MQTT broker connection - retrying")
        self.connected = False
        pipeline.emit("health", {"mqtt": False})

    def _on_message(self, client, userdata, m):
        # an exception escaping a paho callback would kill the network thread -> always contain it
        try:
            self._handle(m)
        except Exception as exc:
            storage.log_event("system", "warning", f"Error while processing {m.topic}: {exc!r}")

    def _handle(self, m):
        self.received += 1
        kind = m.topic.rsplit("/", 1)[-1]
        try:
            msg = json.loads(m.payload.decode())
        except Exception:
            storage.log_event("security", "warning", f"Malformed MQTT payload on {m.topic} dropped")
            return
        transport = {"serial": "mqtt-via-serial-gateway", "replay": "mqtt-replay-device"}.get(msg.get("link"), "mqtt-wifi")
        if kind == "telemetry":
            res = pipeline.process_telemetry(msg, transport)
            for w in list(self.lab_waiters):
                w(msg, res)
        elif kind == "status":
            pipeline.process_status(msg, transport)
        elif kind in ("events", "edge"):
            pipeline.process_info_event(msg, transport)

    def publish(self, topic: str, payload: dict, qos: int = 1, retain: bool = False) -> bool:
        if not self.connected:
            return False
        return self.client.publish(topic, json.dumps(payload, separators=(",", ":")), qos=qos, retain=retain).rc == 0

    def publish_and_wait(self, topic: str, payload: dict, match, timeout: float = 4.0):
        """Publish a raw telemetry message and wait for the pipeline's verdict on it (security lab)."""
        done, box = threading.Event(), {}

        def waiter(msg, res):
            if match(msg):
                box["res"] = res
                done.set()
        self.lab_waiters.append(waiter)
        try:
            if not self.publish(topic, payload):
                return None
            done.wait(timeout)
            return box.get("res")
        finally:
            self.lab_waiters.remove(waiter)


link = MqttLink()
