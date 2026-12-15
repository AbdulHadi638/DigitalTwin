import { h, card, kpi, table, badge, busy, toast, modal, fmt } from "../ui.js";
import { lineChart, barChart } from "../charts.js";
import { C } from "../theme.js";

export default async function ml(root, { store, bus, get, post }) {
  const box = h("div");
  root.append(box);
  const charts = [];
  async function render() {
    charts.forEach((c) => c.destroy()); charts.length = 0;
    box.innerHTML = "";
    const { status, report } = await get("/api/ml/report");
    const env = report?.environment || {};
    const elec = report?.electrical || {};
    const retrain = h("button", { class: "btn p", onclick: (e) => busy(e.currentTarget, async () => { await post("/api/ml/train"); toast("Models retrained"); render(); }) }, "↻ Retrain models");
    box.append(h("div", { class: "grid g4" },
      kpi("Environment model", status.environment_model ? "TRAINED" : "—", `Isolation Forest on ${status.env_rows} baseline rows`, "g"),
      kpi("Trained on", (env.baseline_sessions || []).join(", ") || "—", "session-separated training"),
      kpi("Held-out sessions", (env.test_sessions || []).length, (env.test_sessions || []).join(", ")),
      kpi("Electrical model", status.electrical_model ? "TRAINED" : "WAITING", status.electrical_model ? `${status.elec_rows} virtual rows` : `${elec.rows ?? 0}/${elec.required ?? 30} virtual readings collected`)));
    box.append(h("div", { style: { height: "14px" } }));

    // live score chart
    const cv = h("canvas");
    box.append(card("Live laptop inference", h("div", { class: "chartbox" }, cv), { right: retrain }));
    const lc = lineChart(cv, [{ label: "Isolation Forest score (>0 = anomalous)", borderColor: C.blueHi, fill: true, backgroundColor: "rgba(74,142,224,.12)" },
      { label: "ensemble flag", borderColor: C.red, stepped: true, yAxisID: "y2" }], { y2: { min: 0, max: 3, display: false } });
    charts.push(lc);
    const upd = () => { const rs = store.readings.slice(-150); lc.data.labels = rs.map((r) => `#${r.seq}`);
      lc.data.datasets[0].data = rs.map((r) => r.ml_score); lc.data.datasets[1].data = rs.map((r) => (r.ml_flag ? 1 : 0)); lc.update("none"); };
    upd();
    offTele = bus.on("telemetry", upd);

    box.append(h("div", { style: { height: "14px" } }));
    if (env.comparison) {
      const names = Object.keys(env.comparison);
      const cmp = names.map((n) => ({ n, ...env.comparison[n] }));
      const bc = h("canvas");
      box.append(h("div", { class: "grid g2" },
        card("Detector comparison (held-out session)", h("div", {},
          table([{ label: "Detector", key: "n" }, { label: "Precision", key: "precision" }, { label: "Recall", key: "recall" }, { label: "F1", key: "f1" },
            { label: "ROC-AUC", render: (r) => r.roc_auc ?? "—" }, { label: "Flagged", render: (r) => `${r.flagged}/${r.n}` }], cmp),
          h("div", { class: "note a", style: { marginTop: "10px" } }, h("b", {}, "Ground truth: "), env.ground_truth),
          env.note ? h("div", { class: "note", style: { marginTop: "8px" } }, env.note) : null)),
        card("Precision / recall / F1", h("div", { class: "chartbox tall" }, bc))));
      charts.push(barChart(bc, names.map((n) => n.split(" (")[0]), [
        { label: "precision", data: cmp.map((c) => c.precision), backgroundColor: C.blue },
        { label: "recall", data: cmp.map((c) => c.recall), backgroundColor: C.green },
        { label: "F1", data: cmp.map((c) => c.f1), backgroundColor: C.amber }], { y: { min: 0, max: 1 } }));
      box.append(h("div", { style: { height: "14px" } }));
      const img = (f, t) => h("figure", { onclick: () => modal(h("img", { src: `/reports/ml/${f}?t=${Date.now()}` })) },
        h("img", { src: `/reports/ml/${f}?t=${Date.now()}` }), h("figcaption", {}, h("b", {}, t)));
      box.append(h("div", { class: "gallery" }, img("ml_score_timeline.png", "Isolation Forest vs Edge AI score timelines (amber = reference events)"),
        img("ml_confusion.png", "Confusion matrices on the held-out session")));
      box.append(h("div", { style: { height: "14px" } }));
      box.append(h("div", { class: "grid g2" },
        card("Most anomalous readings (Isolation Forest)", table([{ label: "Session", key: "session_id" }, { label: "Seq", key: "seq" },
          { label: "Score", render: (r) => fmt(r.score, 3) }, { label: "T °C", key: "temp_C" }, { label: "RH %", key: "humidity_pct" },
          { label: "Sound", key: "sound" }, { label: "Main driver", key: "why" }], env.top_anomalies || [], { maxHeight: "320px" })),
        card("Agreement between detectors (Cohen's κ)", table([{ label: "Pair", key: "p" }, { label: "κ", key: "k" }],
          Object.entries(env.agreement_kappa || {}).map(([p, k]) => ({ p, k })), { maxHeight: "320px" }))));
    } else {
      box.append(h("div", { class: "note a" }, env.note || "Evaluation needs a held-out session. Collect a second session and retrain."));
    }
    box.append(h("div", { style: { height: "14px" } }));
    box.append(card("Electrical profile experiment (software-emulated)", h("div", {},
      h("p", { class: "muted", style: { marginTop: 0 } }, "A separate Isolation Forest on virtual-potentiometer channels (R, I, V, P, load, Ohm's-law residual). It is trained automatically once 30 backend_virtual readings exist, and is kept apart from the real-sensor model."),
      h("div", { class: "kv" }, ...Object.entries(elec).flatMap(([k, v]) => [h("div", {}, k), h("div", {}, typeof v === "object" ? JSON.stringify(v) : String(v))])),
      h("div", { class: "row", style: { marginTop: "10px" } },
        h("button", { class: "btn d", onclick: () => post("/api/electrical", { fault_injected: 1 }).then(() => toast("Virtual short-circuit injected")) }, "Inject virtual short-circuit"),
        h("button", { class: "btn", onclick: () => post("/api/electrical", { fault_injected: 0 }).then(() => toast("Fault cleared")) }, "Clear fault")))));
  }
  let offTele = () => {};
  await render();
  return () => { offTele(); charts.forEach((c) => c.destroy()); };
}
