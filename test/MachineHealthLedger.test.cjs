const { expect } = require("chai");
const { ethers } = require("hardhat");
const crypto = require("crypto");

const sha = (buf) => "0x" + crypto.createHash("sha256").update(buf).digest("hex");
const hex = (h) => Buffer.from(h.slice(2), "hex");
const pair = (a, b) => (a < b ? sha(Buffer.concat([hex(a), hex(b)])) : sha(Buffer.concat([hex(b), hex(a)])));
const ZERO = ethers.ZeroHash;

function merkle(leaves) {
  let level = leaves.slice();
  while (level.length > 1) {
    const next = [];
    for (let i = 0; i < level.length; i += 2) next.push(i + 1 < level.length ? pair(level[i], level[i + 1]) : level[i]);
    level = next;
  }
  return level[0];
}

describe("MachineHealthLedger", function () {
  let ledger, owner, writer, attacker, device;
  const leaves = ["r1", "r2", "r3"].map((s) => sha(Buffer.from(s)));
  const root = merkle(leaves);

  function batchArgs(id, prev, overrides = {}) {
    const a = {
      id, device, root, prev,
      batchHash: sha(Buffer.concat([hex(root), hex(prev)])),
      archive: sha(Buffer.from("archive-" + id)),
      cid: "bafkreitestcid" + id, count: 3, first: 1, last: 3, ...overrides,
    };
    return [a.id, a.device, a.root, a.prev, a.batchHash, a.archive, a.cid, a.count, a.first, a.last];
  }

  beforeEach(async () => {
    [owner, writer, attacker] = await ethers.getSigners();
    ledger = await (await ethers.getContractFactory("MachineHealthLedger")).deploy();
    device = sha(Buffer.from("ESP32-MHM-001"));
    await ledger.registerDevice(device, true);
    await ledger.setAuthorizedWriter(writer.address, true);
  });

  it("anchors a valid batch and recomputes the hash chain on-chain", async () => {
    const args = batchArgs(1, ZERO);
    await expect(ledger.connect(writer).anchorBatch(...args)).to.emit(ledger, "BatchAnchored");
    expect(await ledger.latestBatchId()).to.equal(1n);
    expect(await ledger.lastBatchHash()).to.equal(args[4]);
    expect(await ledger.isBatchAnchored(1, args[4])).to.equal(true);
  });

  it("rejects an unauthorized wallet", async () => {
    await expect(ledger.connect(attacker).anchorBatch(...batchArgs(1, ZERO))).to.be.revertedWith("Not authorized writer");
  });

  it("rejects a tampered previous-batch hash", async () => {
    await ledger.connect(writer).anchorBatch(...batchArgs(1, ZERO));
    const forgedPrev = sha(Buffer.from("forged"));
    await expect(ledger.connect(writer).anchorBatch(...batchArgs(2, forgedPrev))).to.be.revertedWith("Previous hash mismatch");
  });

  it("rejects a batch hash that does not match SHA-256(root || prev)", async () => {
    await expect(
      ledger.connect(writer).anchorBatch(...batchArgs(1, ZERO, { batchHash: sha(Buffer.from("x")) }))
    ).to.be.revertedWith("Batch hash mismatch");
  });

  it("rejects out-of-order batch ids and unregistered devices", async () => {
    await expect(ledger.connect(writer).anchorBatch(...batchArgs(2, ZERO))).to.be.revertedWith("Invalid batch sequence");
    await expect(
      ledger.connect(writer).anchorBatch(...batchArgs(1, ZERO, { device: sha(Buffer.from("rogue")) }))
    ).to.be.revertedWith("Device not registered");
  });

  it("only the owner can manage writers", async () => {
    await expect(ledger.connect(attacker).setAuthorizedWriter(attacker.address, true)).to.be.revertedWith("Not contract owner");
  });

  it("verifies a single record with a Merkle proof", async () => {
    await ledger.connect(writer).anchorBatch(...batchArgs(1, ZERO));
    // proof for leaf 0 = [leaf1, leaf2]
    expect(await ledger.verifyRecord(1, leaves[0], [leaves[1], leaves[2]])).to.equal(true);
    expect(await ledger.verifyRecord(1, sha(Buffer.from("fake")), [leaves[1], leaves[2]])).to.equal(false);
  });
});
