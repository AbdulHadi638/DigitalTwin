// Deploys MachineHealthLedger to the local Hardhat chain and writes
// blockchain/deployment.json (address + ABI + roles) for the Python backend.
//   owner  = Hardhat account #0  (admin: registers devices, manages writers)
//   writer = Hardhat account #1  (the backend's anchoring wallet)
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const hre = require("hardhat");

function loadEnv() {
  const env = {};
  const f = path.join(__dirname, "..", ".env");
  if (fs.existsSync(f)) {
    for (const line of fs.readFileSync(f, "utf8").split(/\r?\n/)) {
      const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
      if (m) env[m[1]] = m[2].replace(/^["']|["']$/g, "");
    }
  }
  return env;
}

async function main() {
  const env = loadEnv();
  const deviceId = env.DEVICE_ID || "ESP32-MHM-001";
  const [owner, writer] = await hre.ethers.getSigners();

  const Ledger = await hre.ethers.getContractFactory("MachineHealthLedger", owner);
  const ledger = await Ledger.deploy();
  await ledger.waitForDeployment();
  const address = await ledger.getAddress();

  const deviceHash = "0x" + crypto.createHash("sha256").update(deviceId, "utf8").digest("hex");
  await (await ledger.registerDevice(deviceHash, true)).wait();
  await (await ledger.setAuthorizedWriter(writer.address, true)).wait();

  const artifact = await hre.artifacts.readArtifact("MachineHealthLedger");
  const out = {
    network: "localhost",
    chainId: 31337,
    rpcUrl: "http://127.0.0.1:8545",
    address,
    owner: owner.address,
    writer: writer.address,
    deviceId,
    deviceHash,
    deployedAt: new Date().toISOString(),
    abi: artifact.abi,
  };
  const dir = path.join(__dirname, "..", "blockchain");
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "deployment.json"), JSON.stringify(out, null, 2));
  console.log(`MachineHealthLedger deployed at ${address}`);
  console.log(`  owner  ${owner.address}`);
  console.log(`  writer ${writer.address}`);
  console.log(`  device ${deviceId} -> ${deviceHash}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
