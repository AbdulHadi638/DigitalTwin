import { h, card, kpi, fmt, ago } from "../ui.js";
import { createTwin } from "../twin.js";
import { lineChart, feed, loadBands } from "../charts.js";
import { C } from "../theme.js";

export default async function overview(root, { store, bus, get }) {
  const k = {
    device: kpi("ESP32 device", "—", "", "g"), records: kpi("Readings stored", "—", ""),
    integrity: kpi("Integrity", "—", "", "g"), edge: kpi("Edge AI anomalies", "—", "last 150 live readings", "r"),
    ml: kpi("Laptop ML anomalies", "—", "last 150 live readings", "r"), sec: kpi("Auth / replay", "—", "accepted · rejected"),
  };
  const twin = createTwin();

  const stages = [["esp", "ESP32", "sense · edge AI · sign"], ["mqtt", "MQTT", "Mosquitto / USB"], ["api", "FastAPI", "HMAC · replay · store"],
    ["ml", "AI / ML", "Isolation Forest"], ["ipfs", "IPFS", "batch archive · CID"], ["chain", "Solidity", "anchor · hash-chain"],
    ["ui", "Dashboard", "Node.js · JS"]];
  const stEls = {};
  const strip = h("div", { class: "stage" }, stages.flatMap(([id, t, s], i) => [
    (stEls[id] = h("div", { class: "st" }, h("b", {}, t), h("small", {}, s))), i < stages.length - 1 ? h("span", { class: "ar" }, "→") : null]));
  const flash = (ids, ms = 700) => ids.forEach((id) => { stEls[id].classList.add("lit"); setTimeout(() => stEls[id].classList.remove("lit"), ms); });

  const cv1 = h("canvas"), cv2 = h("canvas");
  const latestKv = h("div", { class: "kv" });

  root.append(
    h("div", { class: "grid g6" }, Object.values(k)),
    h("div", { style: { height: "14px" } }),
    card("Digital twin · physical ↔ virtual", twin.el, { right: h("span", { class: "dim" }, "live mirror of the ESP32 circuit") }),
    h("div", { style: { height: "14px" } }),
    card("End-to-end pipeline", strip, { right: h("span", { class: "dim" }, "stages light up as data flows") }),
    h("div", { style: { height: "14px" } }),
    h("div", { class: "grid g3" },
      card("Temperature & humidity", h("div", { class: "chartbox" }, cv1)),
      card("Sound (peak-to-peak)", h("div", { class: "chartbox" }, cv2)),
      card("Latest reading", latestKv)),
  );

  const flags = () => store.readings.slice(-90).map((r) => (r.edge_flag || r.ml_flag ? 2 : r.load_state ? 1 : 0));
  const c1 = lineChart(cv1, [{ label: "Temp °C", borderColor: C.amber, yAxisID: "y" }, { label: "RH %", borderColor: C.blueHi, yAxisID: "y2" }],
    { y2: { min: 0, max: 100 }, plugins: [loadBands], extra: { plugins: { loadBands: { flags } } } });
  const c2 = lineChart(cv2, [{ label: "sound", borderColor: C.greenHi, fill: true, backgroundColor: "rgba(63,191,127,.12)" }], { y: { min: 0, max: 4200 } });
  const lbl = (r) => `#${r.seq}`;
  const refresh = () => {
    feed(c1, store.readings, lbl, [(r) => r.temp_C, (r) => r.humidity_pct], 90);
    feed(c2, store.readings, lbl, [(r) => r.sound], 90);
  };
  refresh();

  let ov = {};
  async function poll() {
    ov = await get("/api/overview");
    const d = ov.device;
    k.device.set(d.online ? "ONLINE" : "OFFLINE", d.online ? `${d.transport} · boot ${d.boot_id}` : d.last_seen ? `last seen ${Math.round(Date.now() / 1000 - d.last_seen)}s ago` : "waiting for first message", d.online ? "ok" : "bad");
    k.records.set(ov.records.toLocaleString(), `${ov.live_records} live · ${ov.sessions} sessions`);
    const lv = ov.last_verify;
    k.integrity.set(lv ? lv.verdict : `${ov.anchored}/${ov.batches}`, lv ? `verified ${ago(lv.at)} · ${ov.anchored} batches on-chain` : "batches anchored on-chain", lv ? (lv.verdict === "INTACT" ? "ok" : "bad") : "blue");
    k.edge.set(ov.edge_anomalies_recent, "last 150 live readings", ov.edge_anomalies_recent ? "warn" : "ok");
    k.ml.set(ov.ml_anomalies_recent, "last 150 live readings", ov.ml_anomalies_recent ? "warn" : "ok");
    k.sec.set(`${ov.stats.accepted} · ${ov.stats.rejected}`, `accepted · rejected (${Object.keys(ov.stats.reject_reasons).join(", ") || "none"})`, ov.stats.rejected ? "warn" : "ok");
    twin.update(store.latest, { electrical: ov.electrical, ledger: { anchored: ov.anchored, batches: ov.batches } });
    twin.setLink(d.online);
    renderLatest(store.latest);
  }
  function renderLatest(r) {
    latestKv.innerHTML = "";
    if (!r) { latestKv.append(h("div", {}, "no live data yet"), h("div", {}, "connect the ESP32 or start the replay device")); return; }
    const rows = [["Record", r.record_id], ["Received", new Date(r.received_at).toLocaleTimeString()], ["Temperature", `${fmt(r.temp_C)} °C`],
      ["Humidity", `${fmt(r.humidity_pct)} %`], ["Sound p-p / avg", `${r.sound} / ${r.sound_avg}`], ["Load", r.load_state ? "ON" : "OFF"],
      ["Button label", r.label ? "ABNORMAL" : "normal"], ["Edge AI", r.edge_ready ? (r.edge_flag ? `anomaly (${r.edge_feat})` : "normal") : "calibrating"],
      ["Laptop ML", r.ml_flag == null ? "—" : r.ml_flag ? "anomaly" : "normal"], ["Virtual R / I / P", `${r.pot_resistance_ohm} Ω · ${fmt(r.current_mA, 3)} mA · ${fmt(r.power_mW, 3)} mW`],
      ["Auth", r.auth], ["Transport", r.transport]];
    rows.forEach(([a, b]) => latestKv.append(h("div", {}, a), h("div", {}, b ?? "—")));
  }
  await poll();
  const t = setInterval(() => poll().catch(() => {}), 4000);
  const offs = [
    bus.on("telemetry", (r) => { refresh(); twin.update(r, { electrical: ov.electrical }); renderLatest(r); flash(["esp", "mqtt", "api", "ml", "ui"]); }),
    bus.on("batch_sealed", () => flash(["ipfs"], 1500)),
    bus.on("batch_anchored", () => flash(["chain"], 1500)),
    bus.on("electrical", (p) => { ov.electrical = p; twin.update(null, { electrical: p }); }),
  ];
  return () => { clearInterval(t); offs.forEach((o) => o()); c1.destroy(); c2.destroy(); };
}
