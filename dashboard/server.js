// Node.js dashboard server for the digital twin.
// Serves the JavaScript dashboard and proxies /api, /reports and the /ws/live WebSocket
// to the Python FastAPI backend (the single application backend).
const path = require("path");
const fs = require("fs");
const express = require("express");
const { createProxyMiddleware } = require("http-proxy-middleware");

const env = {};
const envFile = path.join(__dirname, "..", ".env");
if (fs.existsSync(envFile)) {
  for (const line of fs.readFileSync(envFile, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m) env[m[1]] = m[2];
  }
}
const API = `http://${env.API_HOST || "127.0.0.1"}:${env.API_PORT || 8000}`;
const PORT = Number(env.DASHBOARD_PORT || 3000);

const app = express();
const apiProxy = createProxyMiddleware({ target: API, changeOrigin: true, pathFilter: ["/api", "/reports"] });
const wsProxy = createProxyMiddleware({ target: API, ws: true, changeOrigin: true, pathFilter: "/ws" });
app.use(apiProxy);
app.use(wsProxy);
const CHARTJS = path.join(__dirname, "..", "node_modules", "chart.js", "dist", "chart.umd.js");
app.get("/vendor/chart.umd.js", (req, res) => res.type("application/javascript").sendFile(CHARTJS));
app.use(express.static(path.join(__dirname, "public")));

const server = app.listen(PORT, "127.0.0.1", () =>
  console.log(`[dashboard] listening on http://127.0.0.1:${PORT}  (API -> ${API})`));
server.on("upgrade", wsProxy.upgrade);
