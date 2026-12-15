# Architecture - Blockchain-Based Digital Twin Data Integrity (Topic 15)

```
 PHYSICAL TWIN (your circuit)                          VIRTUAL TWIN (laptop)
 ┌──────────────────────────────┐   MQTT over Wi-Fi    ┌──────────────────────────────────────────────┐
 │ ESP32 DevKit  (C++ firmware) │ ───────────────────▶ │ MQTT broker  (Mosquitto, or Aedes fallback)  │
 │  DHT22  GPIO4   temp / RH    │   machine/esp32-01/* │        │                                     │
 │  KY-038 GPIO34  sound p-p    │                      │        ▼  paho-mqtt subscriber               │
 │  MOSFET GPIO25  load ON/OFF  │   USB serial "TLM"   │ Python FastAPI  (single application backend) │
 │  Button GPIO32  label        │ ──▶ serial_gateway ─▶│   validate → HMAC-SHA256 → replay/freshness   │
 │  Buzzer GPIO26  alert        │      (republishes    │   → virtual potentiometer (I, V, P)           │
 │  INA219 I2C     (dead)       │       to MQTT)       │   → laptop ML (IsolationForest/LOF/robust-z)  │
 │  Edge AI z-score (edge_ai.h) │ ◀─────────────────── │   → CSV store → batch (10 records)            │
 │  HMAC signing (mbedTLS)      │  signed commands     │       SHA-256 leaves → Merkle root            │
 └──────────────────────────────┘  machine/…/config    │       H(n) = SHA-256(root ‖ H(n-1))           │
                                                       │       archive JSON → IPFS (CIDv1)             │
                                                       │       Web3.py → Solidity anchorBatch()        │
                                                       │   → EDA (pandas, seaborn, SQLite SQL)         │
                                                       │   → REST + WebSocket                          │
                                                       └───────────────┬──────────────────────────────┘
                                                                       │  /api  /ws/live  /reports
                                         Node.js dashboard server (Express proxy) + vanilla JS + Chart.js
                                                                       │
                                         Hardhat local chain (:8545) ◀─┘  MachineHealthLedger.sol
```

| Layer | Technology | Files |
|---|---|---|
| Firmware + Edge AI | Arduino C++ on ESP32, mbedTLS HMAC, PubSubClient | `firmware/esp32_digital_twin/` |
| IoT messaging | MQTT (Mosquitto / Aedes), USB serial gateway | `broker/broker.js`, `config/mosquitto.conf`, `gateway/serial_gateway.py` |
| Backend | Python FastAPI, paho-mqtt | `backend/app.py`, `backend/ingest/` |
| Security | HMAC-SHA256, replay guard, signed downlink | `backend/security/` |
| Electrical twin | virtual potentiometer (INA219 not operational) | `backend/electrical.py` |
| AI / ML | scikit-learn IsolationForest + LOF + robust-z; Python replica of Edge AI | `backend/ml/` |
| EDA | pandas, NumPy, SciPy, Matplotlib, Seaborn, SQLite | `backend/eda/` |
| Integrity | SHA-256, Merkle tree, hash chain, IPFS CIDv1 | `backend/ledger/` |
| Smart contract | Solidity 0.8.24, Hardhat, Web3.py | `contracts/`, `scripts/deploy.cjs`, `test/` |
| Frontend | Node.js (Express) + JavaScript + Chart.js | `dashboard/` |

## Data flow per reading
1. ESP32 samples DHT22 + KY-038 (100 ms peak-to-peak window), reads button/load, runs Edge AI.
2. It signs the canonical string `v1|device|boot|seq|ts|temp|hum|...|fw` with HMAC-SHA256 and publishes JSON
   to `machine/esp32-01/telemetry` (or prints `TLM {json}` on USB for the gateway).
3. FastAPI checks schema/physical ranges, registered device, HMAC, then replay (boot_id, seq, uptime freshness).
4. It adds software-emulated electrical values from the dashboard potentiometer
   (`I = 3.29 V / (R + 220 Ω)`, `P = 3.29 V · I`, zero when the MOSFET is off) tagged `backend_virtual`.
5. Laptop ML scores the reading (2-of-3 vote of IsolationForest, LOF, robust-z) and the electrical model.
6. The record is appended to `data/readings.csv` and queued; every 10 records a batch is sealed:
   canonical archive → SHA-256 → IPFS CID → `anchorBatch()` on the contract, which **recomputes**
   `SHA-256(root ‖ prev)` and requires `prev == lastBatchHash` and an authorized writer.
7. The dashboard receives every step over the WebSocket.

## Honest limitations (by design)
1. INA219 is not operational → current/voltage/power are software-emulated (`electrical_source=backend_virtual`).
2. The virtual potentiometer changes emulated values, not the physical load.
3. Edge AI on the ESP32 cannot see the laptop's emulated electrical values.
4. The real captures contain no manual abnormal labels → evaluation uses transparent rule-derived reference events, reported as such.
5. Hardhat is an in-memory educational chain; on restart the backend re-anchors archived batches after re-checking their hashes.
6. Without a running Kubo node archives live in a local content-addressed store with identical CIDs (not replicated).
7. HMAC proves possession of a shared secret; extracting the secret from the firmware would defeat it.
