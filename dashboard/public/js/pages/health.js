import { h, card, badge, table } from "../ui.js";

export default async function health(root, { get }) {
  const box = h("div");
  root.append(box);
  async function render() {
    const s = await get("/api/health");
    const c = s.chain_detail || {};
    const comps = [
      ["FastAPI backend", true, `uptime ${s.uptime_s}s`, "Python · single application backend"],
      ["MQTT broker", s.mqtt, s.broker, "Mosquitto (or the Aedes fallback) on :1883"],
      ["ESP32 device", s.device_online, s.device_transport || "no recent telemetry", "physical twin"],
      ["IPFS", s.ipfs === "kubo" ? true : null, s.ipfs, s.ipfs === "kubo" ? "Kubo node on :5001, archives pinned" : "Kubo not running: local content-addressed store (identical CIDs)"],
      ["Blockchain", s.chain, c.online ? `block ${c.block} · ${c.latestBatchId} batches` : "offline", "Hardhat local network · MachineHealthLedger"],
      ["Environment ML model", s.models.environment_model, `${s.models.env_rows} training rows`, "Isolation Forest + LOF + robust-z"],
      ["Electrical ML model", s.models.electrical_model ? true : null, `${s.models.elec_rows} rows`, "trains after 30 virtual readings"],
      ["Dashboard", true, "Node.js", "Express server + vanilla JS + Chart.js"],
    ];
    box.innerHTML = "";
    box.append(h("div", { class: "grid g4" }, comps.map(([n, ok, d, x]) => h("div", { class: "card" },
      h("h2", {}, n, h("span", { class: "r" }, ok === true ? badge("UP", "ok") : ok === false ? badge("DOWN", "bad") : badge("DEGRADED", "warn"))),
      h("div", { style: { fontSize: "15px", fontWeight: 600 } }, d), h("div", { class: "dim", style: { marginTop: "4px" } }, x)))));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(card("Blockchain detail", table(["Field", "Value"], Object.entries(c).map(([k, v]) => [k, h("span", { class: "mono" }, String(v))]))));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(card("Pipeline counters", table(["Counter", "Value"], [["accepted readings", s.accepted], ["rejected messages", s.rejected], ["records awaiting the next batch", s.pending_records]])));
  }
  await render();
  const t = setInterval(() => render().catch(() => {}), 4000);
  return () => clearInterval(t);
}
