import { h, card, kpi, badge, toast, busy, fmt } from "../ui.js";
import { lineChart } from "../charts.js";
import { C } from "../theme.js";

export default async function edge(root, { store, bus, get, post }) {
  const k = { ready: kpi("Edge readiness", "—", ""), score: kpi("Current max |z|", "—", ""), flags: kpi("Edge anomalies", "—", "in view", "r"),
    agree: kpi("Edge ↔ ML agreement", "—", "same decision", "g") };
  const gauge = h("i", { style: { width: "0%" } });
  const cv = h("canvas");
  const thr = h("input", { type: "number", min: 2, max: 10, step: 0.5, value: 3.5, style: { width: "70px" } });
  const cmd = (action, value) => post("/api/device/command", { action, value }).then((r) => toast(r.published ? `Signed command '${action}' sent` : "Broker offline")).catch((e) => toast(e.message));
  root.append(
    h("div", { class: "grid g4" }, Object.values(k)),
    h("div", { style: { height: "14px" } }),
    h("div", { class: "grid g3" },
      card("Edge AI score vs threshold", h("div", {}, h("div", { class: "chartbox tall" }, cv)), { class: "span2" }),
      card("How the ESP32 decides", h("div", {},
        h("p", { class: "muted", style: { marginTop: 0 } }, "A rolling z-score detector runs inside the firmware (edge_ai.h) and flags anomalies without the laptop:"),
        h("ul", { class: "muted", style: { paddingLeft: "18px", lineHeight: 1.7 } },
          h("li", {}, "features: temperature, humidity, Δhumidity (shared baseline) and log(sound) (one baseline per load state)"),
          h("li", {}, "calibration on the first readings after boot; outliers during calibration are rejected"),
          h("li", {}, "z = |x − μ| / σ, flag when max z > threshold"),
          h("li", {}, "only normal, unlabelled readings update the baseline → anomalies are never learned as normal"),
          h("li", {}, "the virtual electrical values are NOT available on the ESP32 — edge inference uses real sensors only")),
        h("div", { class: "row", style: { marginTop: "10px" } },
          h("span", { class: "muted" }, "Threshold"), thr,
          h("button", { class: "btn p", onclick: () => cmd("set_threshold", thr.value) }, "Send to ESP32"),
          h("button", { class: "btn", onclick: () => cmd("recalibrate") }, "Recalibrate"),
          h("button", { class: "btn", onclick: () => cmd("buzz") }, "Test buzzer")),
        h("div", { class: "gauge", style: { marginTop: "14px" } }, gauge),
        h("div", { class: "dim", style: { fontSize: "11px", marginTop: "4px" } }, "live |z| relative to threshold")))),
  );
  const chart = lineChart(cv, [
    { label: "edge max |z|", borderColor: C.greenHi, fill: true, backgroundColor: "rgba(63,191,127,.12)" },
    { label: "threshold", borderColor: C.red, borderDash: [5, 4], borderWidth: 1.2 },
    { label: "ESP32 flag", borderColor: C.amber, stepped: true, yAxisID: "y2", borderWidth: 1 },
    { label: "laptop ML flag", borderColor: C.blueHi, stepped: true, yAxisID: "y2", borderWidth: 1, borderDash: [3, 3] },
  ], { y: { min: 0, suggestedMax: 8 }, y2: { min: 0, max: 4, display: false } });

  function render() {
    const rs = store.readings.slice(-150);
    const t = Number(store.health.edge_threshold || thr.value || 3.5);
    chart.data.labels = rs.map((r) => `#${r.seq}`);
    chart.data.datasets[0].data = rs.map((r) => Math.min(r.edge_score ?? 0, 20));
    chart.data.datasets[1].data = rs.map(() => t);
    chart.data.datasets[2].data = rs.map((r) => (r.edge_flag ? 1.1 : 0));
    chart.data.datasets[3].data = rs.map((r) => (r.ml_flag ? 1.0 : 0));
    chart.update("none");
    const r = store.latest;
    if (r) {
      k.ready.set(r.edge_ready ? "READY" : "CALIBRATING", r.edge_ready ? `baseline learned on boot ${r.boot_id}` : "learning the normal baseline", r.edge_ready ? "ok" : "warn");
      k.score.set(fmt(r.edge_score, 2), r.edge_feat ? `driver: ${r.edge_feat}` : "", r.edge_flag ? "bad" : "ok");
      gauge.style.width = `${Math.min(100, ((r.edge_score || 0) / t) * 100)}%`;
    }
    const scored = rs.filter((x) => x.edge_ready && x.ml_flag != null);
    k.flags.set(rs.filter((x) => x.edge_flag).length, `of ${rs.length} readings in view`);
    const agree = scored.filter((x) => Boolean(x.edge_flag) === Boolean(x.ml_flag)).length;
    k.agree.set(scored.length ? `${Math.round((100 * agree) / scored.length)}%` : "—", `${scored.length} comparable readings`);
  }
  render();
  const off = bus.on("telemetry", render);
  return () => { off(); chart.destroy(); };
}
