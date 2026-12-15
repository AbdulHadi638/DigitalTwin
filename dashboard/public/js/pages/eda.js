import { h, card, table, busy, toast, modal } from "../ui.js";
import { lineChart } from "../charts.js";
import { C } from "../theme.js";

export default async function eda(root, { get, post }) {
  const box = h("div");
  root.append(box);
  let charts = [];
  async function render() {
    charts.forEach((c) => c.destroy()); charts = [];
    box.innerHTML = "";
    const r = await get("/api/eda/report");
    const run = h("button", { class: "btn p", onclick: (e) => busy(e.currentTarget, async () => { await post("/api/eda/run"); toast("EDA regenerated"); render(); }) }, "↻ Re-run EDA on all data");
    if (r.status === "not_generated") { box.append(h("div", { class: "note a" }, "EDA not generated yet. "), run); return; }

    box.append(h("div", { class: "grid g3" },
      card("Key insights (auto-generated)", h("ul", { style: { margin: 0, paddingLeft: "18px", lineHeight: 1.65 } }, r.insights.map((i) => h("li", {}, i))),
        { class: "span2", right: run }),
      card("Dataset", h("div", { class: "kv" },
        h("div", {}, "Readings"), h("div", {}, r.rows), h("div", {}, "Sessions"), h("div", {}, r.sessions.join(", ")),
        h("div", {}, "Real channels"), h("div", {}, r.real_channels.join(", ")),
        h("div", {}, "Emulated channels"), h("div", {}, r.emulated_channels.join(", ")),
        h("div", {}, "Generated"), h("div", {}, new Date(r.generated_at).toLocaleString()),
        h("div", {}, "SQL database"), h("div", { class: "mono" }, "data/analytics.db (SQLite)")))));
    box.append(h("div", { style: { height: "14px" } }));

    // interactive session comparison (Chart.js)
    const sel = h("select", {}, ["temp_C", "humidity_pct", "sound", "dew_point_C"].map((v) => h("option", { value: v }, v)));
    const cv = h("canvas");
    box.append(card("Interactive session comparison", h("div", { class: "chartbox tall" }, cv), { right: sel }));
    const palette = [C.blueHi, C.greenHi, C.amber, C.violet, C.red, C.teal];
    const draw = () => {
      charts.forEach((c) => c.destroy());
      const ds = Object.entries(r.series).map(([s, d], i) => ({ label: s, data: d.t_s.map((t, j) => ({ x: t, y: d[sel.value][j] })),
        borderColor: palette[i % palette.length], showLine: true, pointRadius: 0, borderWidth: 1.6 }));
      charts = [new window.Chart(cv, { type: "scatter", data: { datasets: ds },
        options: { scales: { x: { title: { display: true, text: "time in session [s]" }, grid: { color: C.border } }, y: { grid: { color: C.border } } } } })];
    };
    sel.addEventListener("change", draw);
    draw();
    box.append(h("div", { style: { height: "14px" } }));

    box.append(h("div", { class: "grid g2" },
      card("Descriptive statistics", table(["variable", "n", "mean", "median", "std", "min", "max", "iqr", "skew", "kurtosis"].map((k) => ({ label: k, key: k })), r.descriptive)),
      card("Load ON vs OFF · Mann-Whitney U", table([{ label: "variable", key: "variable" }, { label: "median ON", key: "median_on" },
        { label: "median OFF", key: "median_off" }, { label: "p-value", key: "p_value" }, { label: "effect r", key: "rank_biserial" },
        { label: "sig. 5 %", render: (x) => (x.significant_5pct ? "yes" : "no") }], r.load_tests))));
    box.append(h("div", { style: { height: "14px" } }));

    box.append(h("h3", { class: "muted", style: { fontSize: "12px", letterSpacing: "1px", textTransform: "uppercase" } }, "Figures (Python · pandas · seaborn · matplotlib)"));
    box.append(h("div", { class: "gallery" }, r.figures.map((f) => h("figure", { onclick: () => modal(h("div", {}, h("h3", {}, f.title), h("img", { src: `/reports/eda/${f.file}` }), h("p", { class: "muted" }, f.caption))) },
      h("img", { src: `/reports/eda/${f.file}?t=${Date.now()}`, loading: "lazy" }), h("figcaption", {}, h("b", {}, f.title), f.caption)))));
    box.append(h("div", { style: { height: "14px" } }));

    box.append(h("h3", { class: "muted", style: { fontSize: "12px", letterSpacing: "1px", textTransform: "uppercase" } }, "SQL analytics (SQLite · window functions · CTEs)"));
    box.append(h("div", { class: "grid g2" }, r.sql.map((q) => card(q.title,
      h("div", {}, q.error ? h("div", { class: "note a" }, q.error) : table(q.columns.map((c, i) => ({ label: c, render: (row) => row[i] })), q.rows, { maxHeight: "260px" }),
        h("details", {}, h("summary", {}, "show SQL"), h("pre", { class: "mono" }, q.sql)))))));
  }
  await render();
  return () => charts.forEach((c) => c.destroy());
}
