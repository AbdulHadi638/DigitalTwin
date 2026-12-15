// Animated SVG of the digital twin: PHYSICAL twin (your ESP32 circuit) <-> VIRTUAL twin (laptop).
import { C } from "./theme.js";

const NS = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text != null) e.textContent = text;
  return e;
}

export function createTwin() {
  const svg = s("svg", { viewBox: "0 0 960 330", class: "twin", width: "100%" });
  const g = (attrs = {}) => { const x = s("g", attrs); svg.appendChild(x); return x; };
  const add = (parent, el) => { parent.appendChild(el); return el; };

  // defs
  const defs = add(svg, s("defs"));
  const grad = add(defs, s("linearGradient", { id: "tw-g", x1: 0, x2: 1 }));
  add(grad, s("stop", { offset: "0", "stop-color": C.blue }));
  add(grad, s("stop", { offset: "1", "stop-color": C.green }));

  // ---------- PHYSICAL TWIN
  const P = g();
  add(P, s("rect", { x: 8, y: 8, width: 420, height: 314, rx: 14, fill: "#11151b", stroke: C.border }));
  add(P, s("text", { x: 24, y: 32, fill: C.muted, "font-size": 11, "letter-spacing": 1.5 }, "PHYSICAL TWIN · ESP32 CIRCUIT"));
  // board
  add(P, s("rect", { x: 28, y: 70, width: 140, height: 190, rx: 8, fill: "#0f2a1d", stroke: "#2b6b48" }));
  add(P, s("rect", { x: 58, y: 110, width: 80, height: 70, rx: 4, fill: "#1b1f27", stroke: "#3a414d" }));
  add(P, s("text", { x: 98, y: 150, "text-anchor": "middle", fill: C.text, "font-size": 12, "font-weight": 700 }, "ESP32"));
  add(P, s("text", { x: 98, y: 245, "text-anchor": "middle", fill: "#7fbf9c", "font-size": 10 }, "DevKit · Edge AI"));
  const led = add(P, s("circle", { cx: 150, cy: 84, r: 5, fill: C.dim }));
  for (let i = 0; i < 9; i++) add(P, s("rect", { x: 168, y: 82 + i * 19, width: 8, height: 5, fill: "#b9a46a" }));

  // modules
  const mod = (y, title, gpio) => {
    add(P, s("path", { d: `M176 ${y + 22} H 238`, stroke: "#3a414d", "stroke-width": 2, fill: "none" }));
    add(P, s("text", { x: 182, y: y + 17, fill: C.dim, "font-size": 9 }, gpio));
    add(P, s("rect", { x: 238, y, width: 176, height: 46, rx: 8, fill: C.panel2, stroke: C.border2 }));
    add(P, s("text", { x: 248, y: y + 16, fill: C.muted, "font-size": 10, "font-weight": 600 }, title));
  };
  mod(44, "DHT22 · temp / humidity", "GPIO4");
  const tTxt = add(P, s("text", { x: 248, y: 80, fill: C.text, "font-size": 15, "font-weight": 700 }, "—"));
  mod(100, "KY-038 · sound", "GPIO34");
  const bars = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => add(P, s("rect", { x: 250 + i * 16, y: 136, width: 10, height: 2, rx: 2, fill: C.greenHi })));
  const sTxt = add(P, s("text", { x: 404, y: 140, "text-anchor": "end", fill: C.text, "font-size": 12 }, "—"));
  mod(156, "IRLZ34N MOSFET · load", "GPIO25");
  add(P, s("path", { d: "M250 188 l6 -6 l6 12 l6 -12 l6 12 l6 -12 l6 12 l6 -6", stroke: C.amber, fill: "none", "stroke-width": 1.6 }));
  add(P, s("text", { x: 302, y: 193, fill: C.dim, "font-size": 9 }, "R + 220Ω"));
  const loadLed = add(P, s("circle", { cx: 395, cy: 186, r: 7, fill: "#2a2f37" }));
  const loadTxt = add(P, s("text", { x: 380, y: 190, "text-anchor": "end", fill: C.muted, "font-size": 10 }, "OFF"));
  mod(212, "Push-button · label", "GPIO32");
  const btn = add(P, s("circle", { cx: 395, cy: 240, r: 8, fill: "#2a2f37", stroke: C.border2 }));
  const btnTxt = add(P, s("text", { x: 248, y: 248, fill: C.muted, "font-size": 11 }, "normal"));
  mod(268, "Buzzer · INA219 (offline)", "GPIO26");
  const buzz = add(P, s("text", { x: 248, y: 304, fill: C.muted, "font-size": 11 }, "silent · I²C: no device"));

  // ---------- LINK
  const L = g();
  const link = add(L, s("path", { d: "M430 165 H 528", stroke: "url(#tw-g)", "stroke-width": 3, fill: "none", class: "flow" }));
  add(L, s("text", { x: 479, y: 150, "text-anchor": "middle", fill: C.muted, "font-size": 10 }, "HMAC-signed"));
  const linkTxt = add(L, s("text", { x: 479, y: 186, "text-anchor": "middle", fill: C.text, "font-size": 10.5, "font-weight": 600 }, "no link"));
  const pkt = add(L, s("circle", { cx: 430, cy: 165, r: 4, fill: C.greenHi, opacity: 0 }));

  // ---------- VIRTUAL TWIN
  const V = g();
  add(V, s("rect", { x: 532, y: 8, width: 420, height: 314, rx: 14, fill: "#10141b", stroke: "#24406a" }));
  add(V, s("text", { x: 548, y: 32, fill: C.muted, "font-size": 11, "letter-spacing": 1.5 }, "VIRTUAL TWIN · LAPTOP"));
  // virtual pot knob
  add(V, s("circle", { cx: 600, cy: 105, r: 40, fill: C.panel2, stroke: C.border2, "stroke-width": 2 }));
  const arc = add(V, s("path", { d: "", stroke: "url(#tw-g)", "stroke-width": 5, fill: "none", "stroke-linecap": "round" }));
  const needle = add(V, s("line", { x1: 600, y1: 105, x2: 600, y2: 72, stroke: "#e8eef5", "stroke-width": 3, "stroke-linecap": "round" }));
  const rTxt = add(V, s("text", { x: 600, y: 166, "text-anchor": "middle", fill: C.text, "font-size": 13, "font-weight": 700 }, "—"));
  add(V, s("text", { x: 600, y: 181, "text-anchor": "middle", fill: C.dim, "font-size": 9.5 }, "virtual potentiometer"));
  const iTxt = add(V, s("text", { x: 600, y: 210, "text-anchor": "middle", fill: C.greenHi, "font-size": 12 }, "I —"));
  const pTxt = add(V, s("text", { x: 600, y: 228, "text-anchor": "middle", fill: C.greenHi, "font-size": 12 }, "P —"));
  add(V, s("text", { x: 600, y: 252, "text-anchor": "middle", fill: C.dim, "font-size": 9 }, "software-emulated"));
  add(V, s("text", { x: 600, y: 264, "text-anchor": "middle", fill: C.dim, "font-size": 9 }, "(INA219 down)"));

  const row = (y, label) => {
    add(V, s("text", { x: 680, y, fill: C.muted, "font-size": 10.5 }, label));
    return add(V, s("text", { x: 936, y, "text-anchor": "end", fill: C.text, "font-size": 11.5, "font-weight": 600 }, "—"));
  };
  const vT = row(64, "Mirrored T / RH");
  const vEdge = row(96, "Edge AI (ESP32)");
  const vMl = row(128, "Laptop ML");
  const vElec = row(160, "Electrical model");
  const vAuth = row(192, "Auth · replay");
  const vLed = row(224, "Integrity ledger");
  const vSess = row(256, "Session · seq");
  const vTr = row(288, "Transport");

  let lastPkt = 0;
  function update(r, ctx = {}) {
    if (ctx.electrical) {
      const R = ctx.electrical.pot_resistance_ohm;
      const f = (R - 1000) / 9000; // 0..1
      const ang = (-135 + 270 * f) * Math.PI / 180;
      needle.setAttribute("x2", 600 + 33 * Math.sin(ang));
      needle.setAttribute("y2", 105 - 33 * Math.cos(ang));
      const a0 = -135 * Math.PI / 180;
      const p = (a) => `${600 + 46 * Math.sin(a)} ${105 - 46 * Math.cos(a)}`;
      arc.setAttribute("d", `M ${p(a0)} A 46 46 0 ${270 * f > 180 ? 1 : 0} 1 ${p(ang)}`);
      rTxt.textContent = ctx.electrical.fault_injected ? "SHORT (fault)" : `${(R / 1000).toFixed(2)} kΩ`;
      rTxt.setAttribute("fill", ctx.electrical.fault_injected ? "#f08a85" : C.text);
    }
    if (ctx.ledger) vLed.textContent = `${ctx.ledger.anchored}/${ctx.ledger.batches} batches on-chain`;
    if (!r) return;
    tTxt.textContent = `${r.temp_C ?? "—"} °C   ${r.humidity_pct ?? "—"} %RH`;
    const lvl = Math.min(1, Math.log1p(r.sound || 0) / Math.log1p(4095));
    bars.forEach((b, i) => {
      const hgt = Math.max(2, lvl * 30 * (0.55 + 0.45 * Math.abs(Math.sin(i * 1.7 + Date.now() / 300))));
      b.setAttribute("height", hgt); b.setAttribute("y", 140 - hgt);
      b.setAttribute("fill", lvl > 0.8 ? C.red : lvl > 0.5 ? C.amber : C.greenHi);
    });
    sTxt.textContent = r.sound;
    loadLed.setAttribute("fill", r.load_state ? C.amber : "#2a2f37");
    loadLed.setAttribute("class", r.load_state ? "glow" : "");
    loadLed.style.color = C.amber;
    loadTxt.textContent = r.load_state ? "ON" : "OFF";
    btn.setAttribute("fill", r.label ? C.red : "#2a2f37");
    btnTxt.textContent = r.label ? "PRESSED · abnormal label" : "normal";
    buzz.textContent = r.edge_flag ? "BEEP · edge anomaly" : "silent · I²C: no device";
    buzz.setAttribute("fill", r.edge_flag ? "#f08a85" : C.muted);
    buzz.setAttribute("class", r.edge_flag ? "blink" : "");
    led.setAttribute("fill", C.greenHi);
    linkTxt.textContent = (r.transport || "").replace("mqtt-", "MQTT ").replace("via-serial-gateway", "via USB gateway");

    vT.textContent = `${r.temp_C ?? "—"} °C · ${r.humidity_pct ?? "—"} %`;
    vEdge.textContent = r.edge_ready ? (r.edge_flag ? `ANOMALY · ${r.edge_feat} |z| ${Number(r.edge_score).toFixed(1)}` : `normal · |z| ${Number(r.edge_score).toFixed(1)}`) : "calibrating…";
    vEdge.setAttribute("fill", r.edge_flag ? "#f08a85" : r.edge_ready ? C.greenHi : C.amber);
    vMl.textContent = r.ml_flag == null ? "no model" : r.ml_flag ? `ANOMALY (${r.ml_votes ?? "?"}/3)` : `normal (${r.ml_votes ?? 0}/3)`;
    vMl.setAttribute("fill", r.ml_flag ? "#f08a85" : C.greenHi);
    vElec.textContent = r.elec_ml_flag == null ? "collecting data" : r.elec_ml_flag ? "ANOMALY" : "normal";
    vElec.setAttribute("fill", r.elec_ml_flag ? "#f08a85" : r.elec_ml_flag == null ? C.muted : C.greenHi);
    iTxt.textContent = `I ${Number(r.current_mA ?? 0).toFixed(3)} mA`;
    pTxt.textContent = `P ${Number(r.power_mW ?? 0).toFixed(3)} mW`;
    vAuth.textContent = r.auth === "hmac_sha256_verified" ? "HMAC ✓ · fresh ✓" : r.auth || "—";
    vAuth.setAttribute("fill", C.greenHi);
    vSess.textContent = `${r.boot_id} · #${r.seq}`;
    vTr.textContent = r.transport || "—";
    // packet animation
    const now = performance.now();
    if (now - lastPkt > 300) {
      lastPkt = now;
      let t0 = null;
      const step = (ts) => {
        t0 ??= ts;
        const k = Math.min(1, (ts - t0) / 600);
        pkt.setAttribute("cx", 430 + 98 * k);
        pkt.setAttribute("opacity", k < 1 ? 1 : 0);
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }
  return { el: svg, update, setLink: (ok) => link.setAttribute("stroke-opacity", ok ? 1 : 0.25) };
}
