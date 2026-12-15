import { h, card, fmt, badge } from "../ui.js";
import { lineChart, feed, loadBands } from "../charts.js";
import { C } from "../theme.js";

export default async function live(root, { store, bus }) {
  const N = 150;
  const defs = [
    ["Temperature", "°C", (r) => r.temp_C, C.amber, "DHT22 · real"],
    ["Relative humidity", "%", (r) => r.humidity_pct, C.blueHi, "DHT22 · real"],
    ["Sound peak-to-peak", "ADC", (r) => r.sound, C.greenHi, "KY-038 · real"],
    ["Sound mean", "ADC", (r) => r.sound_avg, C.teal, "KY-038 · real"],
    ["Current", "mA", (r) => r.current_mA, C.violet, "virtual pot · emulated"],
    ["Power", "mW", (r) => r.power_mW, C.red, "virtual pot · emulated"],
  ];
  const vals = [];
  const charts = [];
  const flags = () => store.readings.slice(-N).map((r) => (r.edge_flag || r.ml_flag ? 2 : r.load_state ? 1 : 0));
  const grid = h("div", { class: "grid g2" });
  defs.forEach(([name, unit, fn, color, src]) => {
    const cv = h("canvas");
    const v = h("b", { class: "mono" }, "—");
    vals.push([v, fn, unit]);
    grid.append(card(name, h("div", { class: "chartbox" }, cv),
      { right: h("span", {}, v, " ", badge(src, src.includes("real") ? "ok" : "info")) }));
    const ch = lineChart(cv, [{ label: name, borderColor: color, fill: true, backgroundColor: color + "22" }],
      { plugins: [loadBands], extra: { plugins: { loadBands: { flags } } } });
    charts.push([ch, fn]);
  });
  root.append(
    h("div", { class: "note", style: { marginBottom: "14px" } },
      "Green bands = MOSFET load ON, red bands = anomaly (Edge AI or laptop ML). Temperature, humidity and sound are real ESP32 measurements; " +
      "current and power are calculated by the backend from the virtual potentiometer (upper right) because the INA219 is not operational."),
    grid);
  const refresh = () => {
    charts.forEach(([ch, fn]) => feed(ch, store.readings, (r) => `#${r.seq}`, [fn], N));
    const r = store.latest;
    if (r) vals.forEach(([el, fn, unit]) => (el.textContent = `${fmt(fn(r), unit === "ADC" ? 0 : unit === "mA" || unit === "mW" ? 3 : 1)} ${unit}`));
  };
  refresh();
  const off = bus.on("telemetry", refresh);
  return () => { off(); charts.forEach(([c]) => c.destroy()); };
}
