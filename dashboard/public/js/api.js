// REST + WebSocket client for the FastAPI backend (proxied by the Node.js dashboard server).
export async function get(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}

export async function post(path, body = {}) {
  const r = await fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `${path}: ${r.status}`);
  return data;
}

// Shared live store + event bus
const listeners = {};
export const bus = {
  on(type, fn) { (listeners[type] ||= new Set()).add(fn); return () => listeners[type].delete(fn); },
  emit(type, data) { (listeners[type] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } }); },
};

export const store = { readings: [], events: [], health: {}, latest: null, connected: false };

export function connectWS() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live`);
  ws.onopen = () => { store.connected = true; bus.emit("ws", true); };
  ws.onclose = () => { store.connected = false; bus.emit("ws", false); setTimeout(connectWS, 2000); };
  ws.onmessage = (m) => {
    const { type, data } = JSON.parse(m.data);
    if (type === "telemetry") {
      store.latest = data;
      store.readings.push(data);
      if (store.readings.length > 600) store.readings.shift();
    } else if (type === "event") {
      store.events.unshift(data);
      store.events.length = Math.min(store.events.length, 200);
    } else if (type === "health" || type === "hello") {
      Object.assign(store.health, data);
    }
    bus.emit(type, data);
  };
  setInterval(() => ws.readyState === 1 && ws.send("ping"), 20000);
}
