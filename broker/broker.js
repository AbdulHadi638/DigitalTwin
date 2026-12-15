// Lightweight MQTT broker (Aedes, MQTT 3.1.1) - used automatically when Mosquitto is not installed.
// Same port (1883) and same topics, so the ESP32 / gateway / backend do not care which broker runs.
// Optional auth: set MQTT_USER / MQTT_PASS in .env (must then also be set in firmware/config.h).
const fs = require("fs");
const path = require("path");
const net = require("net");

const env = {};
const envFile = path.join(__dirname, "..", ".env");
if (fs.existsSync(envFile)) {
  for (const line of fs.readFileSync(envFile, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m) env[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
}
const PORT = Number(env.MQTT_PORT || 1883);
const aedes = require("aedes")();

if (env.MQTT_USER) {
  aedes.authenticate = (client, user, pass, cb) => {
    const ok = user === env.MQTT_USER && pass && pass.toString() === env.MQTT_PASS;
    if (!ok) console.log(`[broker] auth FAILED for client ${client ? client.id : "?"}`);
    cb(ok ? null : Object.assign(new Error("bad credentials"), { returnCode: 4 }), ok);
  };
}

aedes.on("client", (c) => console.log(`[broker] + client ${c.id}`));
aedes.on("clientDisconnect", (c) => console.log(`[broker] - client ${c.id}`));
aedes.on("subscribe", (subs, c) => console.log(`[broker]   ${c ? c.id : "?"} subscribed ${subs.map((s) => s.topic).join(", ")}`));

const server = net.createServer(aedes.handle);
server.listen(PORT, "0.0.0.0", () => console.log(`[broker] Aedes MQTT broker listening on 0.0.0.0:${PORT}`));
server.on("error", (e) => {
  if (e.code === "EADDRINUSE") console.log(`[broker] port ${PORT} already in use - another broker (Mosquitto?) is running; using it.`);
  else console.error(e);
  process.exit(0);
});
