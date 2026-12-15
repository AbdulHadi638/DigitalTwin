import { h, card, kpi, table, badge, busy, short, modal, toast } from "../ui.js";

export function proofView(p) {
  if (!p.ok) return h("div", { class: "note a" }, p.error);
  if (!p.batch_id) return h("div", { class: "note" }, `${p.record_id}: ${p.note}`);
  return h("div", {},
    h("h3", {}, `Merkle proof · ${p.record_id}`),
    h("div", { class: "kv" },
      h("div", {}, "Batch"), h("div", {}, `#${p.batch_id} (leaf index ${p.index})`),
      h("div", {}, "Leaf = SHA-256(record)"), h("div", { class: "hash" }, p.leaf),
      h("div", {}, "Proof path"), h("div", {}, p.proof.map((x) => h("div", { class: "hash" }, x))),
      h("div", {}, "Merkle root"), h("div", { class: "hash" }, p.merkle_root),
      h("div", {}, "Valid locally"), h("div", {}, p.local_valid ? badge("VALID", "ok") : badge("INVALID", "bad")),
      h("div", {}, "verifyRecord() on-chain"), h("div", {}, p.onchain_valid == null ? badge("not anchored", "warn") : p.onchain_valid ? badge("VALID (smart contract)", "ok") : badge("INVALID", "bad")),
      h("div", {}, "Anchoring tx"), h("div", { class: "hash" }, p.tx_hash || "—")),
    h("p", { class: "muted" }, "The contract re-hashes the leaf with the proof path (sorted pairs, SHA-256) and compares it with the Merkle root stored on-chain - one record can be proven without revealing the others."));
}

export default async function verify(root, { get, post }) {
  const res = h("div");
  const btn = h("button", { class: "btn gr", onclick: (e) => busy(e.currentTarget, run) }, "✔ Verify dataset integrity now");
  root.append(
    h("div", { class: "grid g2" },
      card("What is checked", h("ol", { class: "muted", style: { margin: 0, paddingLeft: "18px", lineHeight: 1.75 } },
        h("li", {}, "CSV → every record re-hashed (SHA-256) → Merkle root must equal the anchored root"),
        h("li", {}, "Local archive file → SHA-256 must equal archiveSha256"),
        h("li", {}, "IPFS → content behind the CID must hash to archiveSha256 and re-derive the same CID"),
        h("li", {}, "Hash chain → H(n) = SHA-256(root ‖ H(n−1)) and prev links unbroken"),
        h("li", {}, "Blockchain → getBatch() on the smart contract must match the local ledger")), { right: btn }),
      card("Live tamper demo (real dataset, reversible)", h("div", { class: "muted" },
        h("p", { style: { marginTop: 0 } }, "Simulate an insider editing the stored CSV, then verify: the exact batch, record and field are pinpointed against the on-chain Merkle root."),
        h("div", { class: "row" },
          h("button", { class: "btn d", onclick: (e) => busy(e.currentTarget, async () => { toast((await post("/api/demo/tamper", { mode: "edit" })).message); }) }, "✎ Edit a record"),
          h("button", { class: "btn d", onclick: (e) => busy(e.currentTarget, async () => { toast((await post("/api/demo/tamper", { mode: "delete" })).message); }) }, "🗑 Delete a record"),
          h("button", { class: "btn", onclick: (e) => busy(e.currentTarget, async () => { toast((await post("/api/demo/restore")).message); }) }, "↺ Restore")),
        h("p", {}, "Same from a terminal: ", h("span", { class: "mono" }, "python -m tools.tamper [--delete | --restore]"), ". The Security Lab runs this attack on a copy automatically.")))),
    h("div", { style: { height: "14px" } }), res);

  async function run() {
    const r = await post("/api/verify");
    const s = r.summary;
    res.innerHTML = "";
    res.append(h("div", { class: "grid g4" },
      kpi("Verdict", s.verdict, `checked ${new Date(r.verified_at).toLocaleTimeString()}`, s.verdict === "INTACT" ? "g" : "r"),
      kpi("Batches OK", `${s.ok}/${s.batches}`, `${s.unanchored} not yet on-chain`),
      kpi("Records checked", s.records_checked, `${s.records_not_yet_batched} newer records not yet sealed`),
      kpi("Tampered records", s.tampered_records, s.chain_online ? "chain online" : "chain OFFLINE - on-chain check skipped", s.tampered_records ? "r" : "g")));
    res.firstChild.firstChild.querySelector(".v").className = `v ${s.verdict === "INTACT" ? "ok" : "bad"}`;
    res.append(h("div", { style: { height: "14px" } }));
    res.append(card("Batch map (click a cell)", h("div", { class: "verifygrid" }, r.batches.map((b) =>
      h("div", { class: `vcell ${b.status}`, title: `batch #${b.batch_id}: ${b.status}`, onclick: () => modal(batchView(b)) }, b.batch_id)))));
    const bad = r.batches.filter((b) => b.status === "FAIL");
    if (bad.length) {
      res.append(h("div", { style: { height: "14px" } }));
      res.append(card("Tampering detected", h("div", {}, bad.map((b) => h("div", { style: { marginBottom: "12px" } },
        h("div", {}, badge(`batch #${b.batch_id}`, "bad"), " ", b.problems.join(" · ")),
        table([{ label: "Record", render: (t) => h("span", { class: "mono" }, t.record_id) },
          { label: "Change", render: (t) => t.change || Object.entries(t.fields).map(([f, v]) => `${f}: anchored ${v.anchored} → now ${v.now}`).join("; ") }], b.tampered))))));
    }
  }
  function batchView(b) {
    return h("div", {}, h("h3", {}, `Batch #${b.batch_id} - ${b.status}`),
      table([{ label: "Check", key: "k" }, { label: "Result", render: (x) => (x.v == null ? badge("n/a", "n") : x.v ? badge("PASS", "ok") : badge("FAIL", "bad")) }],
        Object.entries(b.checks).map(([k, v]) => ({ k, v }))),
      h("p", { class: "muted" }, `CID ${b.cid} · IPFS ${b.ipfs_mode}`));
  }
  await run();
}
