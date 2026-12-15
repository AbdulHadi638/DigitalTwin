import { h, card, kpi, table, badge, busy } from "../ui.js";

const THREATS = [
  ["Forged / rogue device sends fake readings", "HMAC-SHA256 with a per-device secret; registered-device check", "Backend rejects (bad_hmac / unregistered_device)"],
  ["Captured MQTT packet re-sent later (replay)", "boot_id + strictly increasing seq + uptime freshness window", "Backend rejects (replay)"],
  ["Message modified in transit", "HMAC covers every device field", "Backend rejects (bad_hmac)"],
  ["Historical CSV edited / rows deleted", "SHA-256 leaves → Merkle root anchored on-chain", "Verification pinpoints batch, record and field"],
  ["Archive swapped on storage", "archive SHA-256 + IPFS CID (content addressing) on-chain", "Verification fails (IPFS / archive check)"],
  ["Attacker wallet writes fake batches", "Solidity onlyWriter access control (owner manages writers)", "Contract reverts 'Not authorized writer'"],
  ["History rewritten (re-ordering / prev-hash change)", "Contract enforces batchId+1 and previousHash == chain head, recomputes SHA-256", "Contract reverts"],
  ["Unauthenticated control of the machine", "Downlink commands HMAC-signed, bound to boot_id, monotonic cmd_seq", "ESP32 rejects the command"],
];

export default async function security(root, { get, post }) {
  const res = h("div");
  const btn = h("button", { class: "btn p", onclick: (e) => busy(e.currentTarget, async () => show(await post("/api/security/run"))) }, "▶ Run all 5 attacks");
  root.append(
    card("Assignment 03 · five attack scenarios against the running system", h("div", { class: "muted" },
      "Each attack is executed for real: forged and replayed messages travel through the MQTT broker into the backend; the wallet and hash-chain attacks are real Web3.py transactions against the deployed Solidity contract; the CSV attack edits a copy of the dataset and runs the full verifier."), { right: btn }),
    h("div", { style: { height: "14px" } }), res,
    h("div", { style: { height: "14px" } }),
    card("Threat model · vulnerability → blockchain/crypto mechanism → effect", table(["Vulnerability", "Mechanism", "Outcome"], THREATS)));
  function show(r) {
    res.innerHTML = "";
    if (r.status === "not_run") { res.append(h("div", { class: "note" }, "Not run yet - press the button.")); return; }
    res.append(h("div", { class: "grid g3" },
      kpi("Attacks blocked / detected", `${r.passed}/${r.total}`, `ran ${new Date(r.ran_at).toLocaleTimeString()} in ${r.duration_s}s`, r.passed === r.total ? "g" : "r"),
      kpi("Mechanisms exercised", "5", "HMAC · replay guard · Merkle · access control · hash chain"),
      kpi("Damage to real data", "none", "CSV attack runs on a copy")));
    res.firstChild.firstChild.querySelector(".v").className = `v ${r.passed === r.total ? "ok" : "bad"}`;
    res.append(h("div", { style: { height: "14px" } }));
    res.append(h("div", { class: "grid g2" }, r.results.map((a) => h("div", { class: `card attack ${a.passed ? "pass" : "fail"}` },
      h("h2", {}, `${a.id}. ${a.attack}`, h("span", { class: "r" }, a.passed ? badge("BLOCKED ✓", "ok") : badge("NOT BLOCKED", "bad"))),
      h("div", { class: "kv" }, h("div", {}, "Expected"), h("div", {}, a.expected), h("div", {}, "Path"), h("div", { class: "mono" }, a.path)),
      h("p", { style: { marginBottom: 0 } }, a.evidence)))));
  }
  show(await get("/api/security/results"));
}
