import { h, card, table, badge, modal, fmt } from "../ui.js";
import { proofView } from "./verify.js";

export default async function history(root, { get }) {
  const sessions = await get("/api/sessions");
  const sel = h("select", {}, h("option", { value: "" }, "all sessions"), sessions.map((s) => h("option", { value: s.session_id }, s.session_id)));
  const lim = h("select", {}, [200, 500, 2000].map((n) => h("option", { value: n }, `${n} rows`)));
  const tbox = h("div");
  root.append(
    card("Collection sessions", table([
      { label: "Session", key: "session_id" }, { label: "Role", render: (s) => badge(s.role, s.role === "baseline" ? "ok" : s.role === "test" ? "warn" : "info") },
      { label: "Readings", key: "readings" }, { label: "Duration s", key: "duration_s" }, { label: "Transport", key: "transport" },
      { label: "Labels", key: "labels" }, { label: "Edge flags", key: "edge_flags" }, { label: "ML flags", key: "ml_flags" },
      { label: "Description", render: (s) => h("span", { class: "muted" }, s.description || "") }], sessions)),
    h("div", { style: { height: "14px" } }),
    card("Stored readings", tbox, { right: h("span", { class: "row" }, sel, lim, h("span", { class: "dim" }, "click a row for its Merkle proof")) }));
  async function load() {
    const rows = await get(`/api/readings?limit=${lim.value}${sel.value ? `&session=${encodeURIComponent(sel.value)}` : ""}`);
    tbox.innerHTML = "";
    tbox.append(table([
      { label: "Record", render: (r) => h("span", { class: "mono" }, r.record_id) }, { label: "Seq", key: "seq" },
      { label: "T °C", render: (r) => fmt(r.temp_C) }, { label: "RH %", render: (r) => fmt(r.humidity_pct) }, { label: "Sound", key: "sound" },
      { label: "Load", render: (r) => (r.load_state ? "ON" : "OFF") }, { label: "Label", render: (r) => (r.label ? badge("abnormal", "bad") : "") },
      { label: "Edge", render: (r) => (r.edge_flag ? badge("anomaly", "bad") : r.edge_ready ? badge("ok", "ok") : "") },
      { label: "ML", render: (r) => (r.ml_flag ? badge("anomaly", "bad") : r.ml_flag === 0 ? badge("ok", "ok") : "") },
      { label: "I mA", render: (r) => fmt(r.current_mA, 3) }, { label: "Elec. source", key: "electrical_source" },
      { label: "Transport", key: "transport" }, { label: "Auth", key: "auth" }], rows.reverse(),
      { maxHeight: "560px", onRow: async (r) => modal(proofView(await get(`/api/verify/record/${encodeURIComponent(r.record_id)}`))) }));
  }
  sel.addEventListener("change", load);
  lim.addEventListener("change", load);
  await load();
}
