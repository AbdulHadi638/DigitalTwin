import { h, card, kpi, table, badge, toast } from "../ui.js";

export default async function device(root, { bus, get, post }) {
  const box = h("div");
  root.append(box);
  const cmd = (action, value) => post("/api/device/command", { action, value })
    .then((r) => toast(r.published ? `Signed command '${action}' #${r.command.cmd_seq} published` : "Broker offline")).catch((e) => toast(e.message));
  async function render() {
    const d = await get("/api/device");
    box.innerHTML = "";
    box.append(h("div", { class: "grid g4" },
      kpi("Device", d.online ? "ONLINE" : "OFFLINE", d.device_id, d.online ? "g" : "r"),
      kpi("Transport", (d.transport || "—").replace("mqtt-", "MQTT "), d.link ? `link: ${d.link}` : ""),
      kpi("Firmware", d.fw || "—", `boot ${d.boot_id || "—"} · seq ${d.seq ?? "—"}`),
      kpi("MQTT broker", d.mqtt_connected ? "CONNECTED" : "DOWN", `${d.broker} · ${d.mqtt_messages} msgs`, d.mqtt_connected ? "g" : "r")));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(h("div", { class: "grid g3" },
      card("Secure remote control", h("div", {},
        h("p", { class: "muted", style: { marginTop: 0 } }, "Commands are HMAC-signed by the backend, bound to the current boot session and a monotonic counter; the ESP32 verifies them before acting."),
        h("div", { class: "row" },
          h("button", { class: "btn gr", onclick: () => cmd("load_on") }, "Load ON"),
          h("button", { class: "btn", onclick: () => cmd("load_off") }, "Load OFF"),
          h("button", { class: "btn p", onclick: () => cmd("auto_on") }, "Auto-toggle"),
          h("button", { class: "btn", onclick: () => cmd("buzz") }, "Buzz"),
          h("button", { class: "btn", onclick: () => cmd("recalibrate") }, "Recalibrate edge AI")))),
      card("Device details", h("div", { class: "kv" },
        h("div", {}, "IP / RSSI"), h("div", {}, `${d.ip || "—"} · ${d.rssi ?? "—"} dBm`),
        h("div", {}, "Uptime"), h("div", {}, d.uptime_ms ? `${Math.round(d.uptime_ms / 1000)} s` : "—"),
        h("div", {}, "Auto toggle"), h("div", {}, String(d.auto_toggle ?? "—")),
        h("div", {}, "Edge threshold"), h("div", {}, String(d.edge_threshold ?? "—")),
        h("div", {}, "Last seen"), h("div", {}, d.last_seen ? new Date(d.last_seen * 1000).toLocaleTimeString() : "—"))),
      card("Replay guard state", h("div", { class: "kv" },
        h("div", {}, "Current boot"), h("div", { class: "mono" }, d.replay_guard.boot_id || "—"),
        h("div", {}, "Last accepted seq"), h("div", {}, d.replay_guard.last_seq ?? "—"),
        h("div", {}, "Last device ts"), h("div", {}, d.replay_guard.last_ts != null ? `${d.replay_guard.last_ts} ms` : "—"),
        h("div", {}, "Superseded boots"), h("div", {}, (d.replay_guard.old_boots || []).length)))));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(h("div", { class: "grid g2" },
      card("MQTT topics", table(["Topic", "Purpose"], [[d.topics.telemetry, "signed sensor telemetry + edge AI output"], [d.topics.edge, "edge AI events"],
        [d.topics.status, "online/offline (LWT, retained)"], [d.topics.events, "button & load events"], [d.topics.config, "signed downlink commands"]])),
      card("Ingestion statistics", h("div", { class: "kv" },
        h("div", {}, "Accepted"), h("div", { class: "ok" }, d.stats.accepted),
        h("div", {}, "Rejected"), h("div", { class: d.stats.rejected ? "bad" : "" }, d.stats.rejected),
        h("div", {}, "Rejected by reason"), h("div", {}, Object.entries(d.stats.reject_reasons).map(([k, v]) => badge(`${k}: ${v}`, "bad"))),
        h("div", {}, "By transport"), h("div", {}, Object.entries(d.stats.by_transport).map(([k, v]) => badge(`${k}: ${v}`, "info")))))));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(card("Connecting the ESP32", h("div", { class: "muted" },
      h("p", { style: { marginTop: 0 } }, h("b", {}, "USB (default): "), "flash the firmware with WIFI_SSID empty, then start the stack with ", h("span", { class: "mono" }, "python launch.py --gateway"), ". Signed lines on USB are forwarded to MQTT."),
      h("p", {}, h("b", {}, "Wi-Fi: "), "set WIFI_SSID / WIFI_PASS / MQTT_HOST (this laptop's IPv4) in firmware/esp32_digital_twin/config.h; the ESP32 publishes to the broker directly and falls back to USB automatically if Wi-Fi drops."))));
  }
  await render();
  const t = setInterval(() => render().catch(() => {}), 5000);
  return () => clearInterval(t);
}
