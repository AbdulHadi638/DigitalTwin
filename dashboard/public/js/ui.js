// Tiny DOM toolkit: h() builder + common widgets.
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const card = (title, body, opts = {}) =>
  h("div", { class: `card ${opts.class || ""}` }, title ? h("h2", {}, title, opts.right ? h("span", { class: "r" }, opts.right) : null) : null, body);

export function kpi(label, value, sub, tone = "") {
  const v = h("div", { class: "v" }, value);
  const s = h("div", { class: "s" }, sub || "");
  const el = h("div", { class: `card kpi ${tone}` }, h("div", { class: "l" }, label), v, s);
  el.set = (val, subtext, cls) => { v.textContent = val; if (subtext != null) s.textContent = subtext; if (cls != null) v.className = "v " + cls; };
  return el;
}

export const badge = (text, tone = "n") => h("span", { class: `badge ${tone}` }, text);

export function table(columns, rows, opts = {}) {
  const thead = h("thead", {}, h("tr", {}, columns.map((c) => h("th", {}, c.label ?? c))));
  const tbody = h("tbody", {});
  for (const r of rows) {
    const tr = h("tr", { class: opts.onRow ? "click" : "" },
      columns.map((c) => {
        const key = c.key ?? c;
        const v = c.render ? c.render(r) : Array.isArray(r) ? r[columns.indexOf(c)] : r[key];
        return h("td", { class: c.class || "" }, v == null ? h("span", { class: "dim" }, "—") : v);
      }));
    if (opts.onRow) tr.addEventListener("click", () => opts.onRow(r));
    tbody.appendChild(tr);
  }
  return h("div", { class: "tablewrap", style: opts.maxHeight ? { maxHeight: opts.maxHeight } : null }, h("table", {}, thead, tbody));
}

export function modal(content) {
  const m = h("div", { class: "modal", onclick: (e) => { if (e.target === m) m.remove(); } },
    h("div", { class: "box" }, h("div", { class: "row", style: { justifyContent: "flex-end" } },
      h("button", { class: "btn", onclick: () => m.remove() }, "Close ✕")), content));
  document.body.appendChild(m);
  return m;
}

export function toast(text, ms = 2600) {
  const t = h("div", { class: "toast" }, text);
  document.body.appendChild(t);
  setTimeout(() => t.remove(), ms);
}

export const short = (s, n = 10) => (s ? (s.length > 2 * n + 2 ? `${s.slice(0, n + 2)}…${s.slice(-n)}` : s) : "—");
export const fmt = (v, d = 1) => (v == null || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
export const ago = (iso) => {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  return s < 60 ? `${Math.round(s)}s ago` : s < 3600 ? `${Math.round(s / 60)}m ago` : `${Math.round(s / 3600)}h ago`;
};
export const time = (iso) => (iso ? new Date(iso).toLocaleTimeString() : "");

export async function busy(btn, fn) {
  const label = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = "⏳ working…";
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = label; }
}

const sevIcon = { critical: "⛔", warning: "⚠", success: "✓", info: "•" };
export function eventEl(e) {
  return h("div", { class: `ev ${e.severity}` },
    h("div", { class: "t" }, h("span", {}, `${sevIcon[e.severity] || "•"} ${e.kind}`), h("span", {}, time(e.time))),
    h("div", { class: "m" }, e.message));
}
