// Dashboard entry: layout, navigation, header potentiometer, status pills, activity rail, router.
import { injectTheme } from "./theme.js";
import { h, toast, eventEl } from "./ui.js";
import { get, post, bus, store, connectWS } from "./api.js";
import { setupCharts } from "./charts.js";
import overview from "./pages/overview.js";
import live from "./pages/live.js";
import edgeai from "./pages/edge.js";
import ml from "./pages/ml.js";
import eda from "./pages/eda.js";
import history from "./pages/history.js";
import blockchain from "./pages/blockchain.js";
import verify from "./pages/verify.js";
import security from "./pages/security.js";
import device from "./pages/device.js";
import health from "./pages/health.js";
import activity from "./pages/activity.js";

const PAGES = [
  ["Twin", [
    ["overview", "◈", "Overview", "Digital twin status & KPIs", overview],
    ["live", "∿", "Live Monitoring", "Real-time sensor streams", live],
  ]],
  ["Intelligence", [
    ["edge", "⚡", "Edge AI", "On-device anomaly detection (ESP32)", edgeai],
    ["ml", "◎", "Machine Learning", "Laptop Isolation Forest & detector comparison", ml],
    ["eda", "▤", "EDA & SQL", "Exploratory data analysis", eda],
    ["history", "☰", "Data History", "Sessions & stored readings", history],
  ]],
  ["Trust", [
    ["blockchain", "⛓", "Blockchain", "Batch commitments, IPFS CIDs, transactions", blockchain],
    ["verify", "✔", "Verification", "End-to-end dataset integrity", verify],
    ["security", "⛨", "Security Lab", "Assignment-03 attack scenarios", security],
  ]],
  ["System", [
    ["device", "⌁", "IoT Device", "ESP32, MQTT & secure commands", device],
    ["health", "♥", "System Health", "API, broker, IPFS, blockchain", health],
    ["activity", "≡", "Activity Feed", "Anomalies & security events", activity],
  ]],
];
const FLAT = PAGES.flatMap(([, items]) => items);

injectTheme();
setupCharts();

// ---------------------------------------------------------------- layout
const navLinks = {};
const nav = h("nav", { class: "nav" }, PAGES.map(([sec, items]) => [
  h("div", { class: "sec" }, sec),
  items.map(([id, ic, label]) => (navLinks[id] = h("a", { href: `#${id}` }, h("span", { class: "ic" }, ic), label))),
]));
const alertCount = h("span", { class: "cnt", style: { display: "none" } }, "0");
navLinks.activity.appendChild(alertCount);

const side = h("aside", { class: "side" },
  h("div", { class: "brand" },
    h("div", { class: "logo" }, h("i", {}, "◆"), "Digital Twin"),
    h("small", {}, "Machine-health monitoring with blockchain-based data integrity · Topic 15")),
  nav,
  h("div", { class: "sidefoot" }, "ESP32 → MQTT → FastAPI → ML → IPFS → Solidity"));

const title = h("h1", {}, "");
const sub = h("div", { class: "sub" }, "");
const pill = (label) => { const d = h("span", { class: "dot" }); const p = h("span", { class: "pill" }, d, label); p.dot = d; return p; };
const pills = { ws: pill("Live"), device: pill("ESP32"), mqtt: pill("MQTT"), chain: pill("Chain"), ipfs: pill("IPFS") };

// virtual potentiometer - small, upper right
const potVal = h("b", {}, "—");
const potOut = h("span", { class: "val2" }, "");
const slider = h("input", { type: "range", min: 1000, max: 10000, step: 50, value: 6000 });
let potTimer;
slider.addEventListener("input", () => {
  potVal.textContent = `${(slider.value / 1000).toFixed(2)} kΩ`;
  const i = 3.29 / (Number(slider.value) + 220) * 1000;
  potOut.textContent = `${i.toFixed(2)} mA · ${(3.29 * i).toFixed(2)} mW`;
  clearTimeout(potTimer);
  potTimer = setTimeout(() => post("/api/electrical", { pot_resistance_ohm: Number(slider.value) }).catch((e) => toast(e.message)), 180);
});
const pot = h("div", { class: "pot", title: "Virtual potentiometer: software-emulated electrical load (INA219 is not operational)" },
  h("label", {}, "R pot"), slider, potVal, potOut);

const top = h("header", { class: "top" }, h("div", {}, title, sub), h("div", { class: "pills" }, Object.values(pills)), pot);
const content = h("section", { class: "content" });
const feed = h("div", { class: "feed" });
const rail = h("aside", { class: "rail" }, h("h3", {}, "Activity", h("a", { href: "#activity" }, "all →")), feed);
const app = h("div", { class: "app" }, side, h("main", { class: "main" }, top, content), rail);
document.body.appendChild(app);

// ---------------------------------------------------------------- activity rail
let unseen = 0;
function pushEvent(e) {
  feed.prepend(eventEl(e));
  while (feed.childNodes.length > 80) feed.lastChild.remove();
  if (e.severity === "critical" || e.severity === "warning") {
    unseen++;
    alertCount.style.display = "";
    alertCount.textContent = unseen;
  }
}
bus.on("event", pushEvent);

// ---------------------------------------------------------------- status pills
function setPill(p, state, text) {
  p.dot.className = `dot ${state === true ? "ok" : state === false ? "bad" : "warn"}`;
  if (text) p.lastChild.textContent = text;
}
function renderHealth(hl) {
  if (!hl) return;
  setPill(pills.device, hl.device_online, hl.device_online ? `ESP32 · ${(hl.device_transport || "").replace("mqtt-", "")}` : "ESP32 offline");
  setPill(pills.mqtt, hl.mqtt);
  setPill(pills.chain, hl.chain);
  setPill(pills.ipfs, hl.ipfs === "kubo" ? true : "warn", hl.ipfs === "kubo" ? "IPFS Kubo" : "IPFS local-CAS");
}
bus.on("health", renderHealth);
bus.on("hello", renderHealth);
bus.on("ws", (ok) => setPill(pills.ws, ok, ok ? "Live" : "Reconnecting"));
bus.on("electrical", (p) => syncPot(p));
function syncPot(p) {
  if (document.activeElement === slider) return;
  slider.value = p.pot_resistance_ohm;
  potVal.textContent = `${(p.pot_resistance_ohm / 1000).toFixed(2)} kΩ`;
  const i = p.fault_injected ? 3.29 / 220 * 1000 : 3.29 / (p.pot_resistance_ohm + 220) * 1000;
  potOut.textContent = p.fault_injected ? "FAULT · short" : `${i.toFixed(2)} mA · ${(3.29 * i).toFixed(2)} mW`;
  potOut.style.color = p.fault_injected ? "#f08a85" : "";
}

// ---------------------------------------------------------------- router
let cleanup = null;
async function route() {
  const id = (location.hash || "#overview").slice(1);
  const page = FLAT.find((p) => p[0] === id) || FLAT[0];
  Object.values(navLinks).forEach((a) => a.classList.remove("on"));
  navLinks[page[0]].classList.add("on");
  title.textContent = page[2];
  sub.textContent = page[3];
  if (page[0] === "activity") { unseen = 0; alertCount.style.display = "none"; }
  if (cleanup) { try { cleanup(); } catch {} }
  content.innerHTML = "";
  content.scrollTop = 0;
  try {
    cleanup = await page[4](content, { store, bus, get, post });
  } catch (e) {
    content.appendChild(h("div", { class: "note a" }, `Could not load this page: ${e.message}. Is the FastAPI backend running?`));
  }
}
window.addEventListener("hashchange", route);

// ---------------------------------------------------------------- boot
(async function boot() {
  connectWS();
  try {
    const [rd, ev, el, hl] = await Promise.all([get("/api/readings?limit=300"), get("/api/events?limit=60"),
      get("/api/electrical"), get("/api/health")]);
    store.readings = rd.filter((r) => r.transport !== "historical_import");
    store.latest = store.readings[store.readings.length - 1] || null;
    ev.slice().reverse().forEach(pushEvent);
    unseen = 0; alertCount.style.display = "none";
    syncPot(el);
    Object.assign(store.health, hl);
    renderHealth(hl);
  } catch (e) {
    toast("Backend not reachable yet - retrying…");
    setTimeout(boot, 3000);
    return;
  }
  route();
})();
