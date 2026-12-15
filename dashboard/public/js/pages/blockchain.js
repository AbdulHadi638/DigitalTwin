import { h, card, kpi, table, badge, short, busy, toast } from "../ui.js";

export default async function blockchain(root, { bus, get, post }) {
  const box = h("div");
  root.append(box);
  let selected = null;
  async function render() {
    const L = await get("/api/ledger");
    const ch = L.chain;
    box.innerHTML = "";
    box.append(h("div", { class: "grid g4" },
      kpi("Smart contract", ch.online ? "ONLINE" : "OFFLINE", ch.online ? short(ch.address, 6) : "start the Hardhat node", ch.online ? "g" : "r"),
      kpi("On-chain batches", ch.latestBatchId ?? "—", `block ${ch.block ?? "—"} · chainId ${ch.chainId ?? "—"}`, "g"),
      kpi("Sealed off-chain", L.batches.length, `${L.pending_records} records waiting (batch size ${L.batch_size})`),
      kpi("IPFS", L.ipfs_mode === "kubo" ? "KUBO NODE" : "LOCAL CAS", L.ipfs_mode === "kubo" ? "pinned on the local Kubo node" : "same CIDs; start Kubo to pin")));
    box.append(h("div", { style: { height: "14px" } }));

    const chainEls = h("div", { class: "chainviz" });
    L.batches.slice(0, 14).reverse().forEach((b, i, arr) => {
      chainEls.append(h("div", { class: `blk ${selected === b.batch_id ? "sel" : ""}`, onclick: () => { selected = b.batch_id; showBatch(b.batch_id); render(); } },
        h("div", { class: "row" }, h("span", { class: "id" }, `#${b.batch_id}`), b.anchored ? badge("on-chain", "ok") : badge("queued", "warn")),
        h("div", { class: "h" }, `prev ${short(b.previous_hash, 4)}`), h("div", { class: "h" }, `hash ${short(b.batch_hash, 4)}`),
        h("div", { class: "h" }, `${b.record_count} records`)));
      if (i < arr.length - 1) chainEls.append(h("span", { class: "link" }, "⟶"));
    });
    const seal = h("button", { class: "btn", onclick: (e) => busy(e.currentTarget, async () => { const r = await post("/api/ledger/seal"); toast(r.sealed ? `Batch #${r.sealed.batch_id} sealed` : "Nothing pending"); render(); }) }, "Seal pending records now");
    box.append(card("Hash chain (latest batches)  ·  H(n) = SHA-256( MerkleRoot(n) ‖ H(n−1) ), recomputed on-chain", chainEls, { right: seal }));
    box.append(h("div", { style: { height: "14px" } }));
    box.append(h("div", { class: "grid g2" },
      card("Batch ledger", table([
        { label: "#", key: "batch_id" }, { label: "Records", key: "record_count" },
        { label: "Merkle root", render: (b) => h("span", { class: "hash" }, short(b.merkle_root, 5)) },
        { label: "IPFS CID", render: (b) => h("span", { class: "hash" }, short(b.cid, 6)) },
        { label: "Tx / block", render: (b) => (b.tx_hash ? h("span", { class: "hash" }, `${short(b.tx_hash, 4)} · ${b.block}`) : h("span", { class: "warn" }, b.error || "pending")) },
        { label: "Status", render: (b) => (b.anchored ? badge("anchored", "ok") : badge("queued", "warn")) }], L.batches,
        { maxHeight: "520px", onRow: (b) => { selected = b.batch_id; showBatch(b.batch_id); } })),
      detail));
    if (selected == null && L.batches.length) { selected = L.batches[0].batch_id; showBatch(selected); }
  }
  const detail = card("Batch detail", h("div", { class: "muted" }, "select a batch"));
  async function showBatch(id) {
    const d = await get(`/api/ledger/${id}`);
    const e = d.entry, o = d.onchain;
    const body = h("div", {},
      h("div", { class: "kv" },
        h("div", {}, "Batch"), h("div", {}, `#${e.batch_id} · ${e.record_count} records · seq ${e.first_seq}–${e.last_seq}`),
        h("div", {}, "Sessions"), h("div", {}, e.session_ids.join(", ")),
        h("div", {}, "Merkle root"), h("div", { class: "hash" }, e.merkle_root),
        h("div", {}, "Previous hash"), h("div", { class: "hash" }, e.previous_hash),
        h("div", {}, "Batch hash"), h("div", { class: "hash" }, e.batch_hash),
        h("div", {}, "Archive SHA-256"), h("div", { class: "hash" }, e.archive_sha256),
        h("div", {}, "IPFS CID"), h("div", { class: "hash" }, `${e.cid}  (${e.ipfs_mode})`),
        h("div", {}, "Transaction"), h("div", { class: "hash" }, e.tx_hash || "—"),
        h("div", {}, "Block · gas"), h("div", {}, `${e.block ?? "—"} · ${e.gas_used ?? "—"}`),
        h("div", {}, "Sealed · anchored"), h("div", {}, `${e.sealed_at} · ${e.anchored_at || "—"}`)),
      h("div", { style: { marginTop: "10px" } }, o
        ? h("div", { class: "note g" }, `On-chain record matches: root ${o.merkleRoot === e.merkle_root ? "✓" : "✗"} · batch hash ${o.batchHash === e.batch_hash ? "✓" : "✗"} · CID ${o.ipfsCid === e.cid ? "✓" : "✗"} · writer ${short(o.writer, 5)} · timestamp ${new Date(o.anchoredAt * 1000).toLocaleTimeString()}`)
        : h("div", { class: "note a" }, "Not on-chain (yet).")),
      h("details", {}, h("summary", {}, "archive JSON stored on IPFS"), h("pre", { class: "mono" }, JSON.stringify(d.archive, null, 1))));
    detail.innerHTML = "";
    detail.append(h("h2", {}, `Batch #${id}`), body);
  }
  await render();
  const offs = [bus.on("batch_anchored", render), bus.on("batch_sealed", render)];
  return () => offs.forEach((o) => o());
}
