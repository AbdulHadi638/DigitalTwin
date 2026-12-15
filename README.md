# Blockchain-Based Digital Twin Data Integrity - Machine Health Monitoring
*Semester project Topic 15 · Blockchain Technologies & Applications Assignment 03*

A **physical twin** (ESP32 + DHT22 + KY-038 + MOSFET load + push-button + buzzer) and a **virtual twin**
(Python FastAPI + ML + EDA + Node.js/JavaScript dashboard) kept in sync over MQTT, with every reading
authenticated (HMAC-SHA256), replay-protected, archived on IPFS and committed to a Solidity smart contract.

**→ Setup and run instructions: [START_HERE.md](START_HERE.md)**

## Screenshot

![Digital Twin dashboard, Overview page: live device status, KPI cards, physical ESP32 twin mirrored by the virtual twin on the laptop, and the activity feed](docs/overview.jpg)

*Overview page: ESP32 online, 27/27 batches anchored on-chain, Edge AI and laptop ML anomaly counts, and the physical ↔ virtual twin side by side.*

| Stage | What runs | Where |
|---|---|---|
| Firmware + Edge AI | Arduino C++: sensing, rolling z-score anomaly detection, HMAC signing, signed-command handling | `firmware/esp32_digital_twin/` |
| IoT transport | MQTT topics `machine/esp32-01/{telemetry,edge,status,events,config}`; USB serial gateway fallback | `broker/`, `gateway/` |
| Backend | FastAPI: validation, HMAC, replay guard, virtual potentiometer, storage, REST + WebSocket | `backend/` |
| AI / ML | Isolation Forest (+ LOF + robust-z ensemble), session-separated evaluation, Edge-AI replica | `backend/ml/` |
| EDA | pandas/seaborn figures, SciPy tests, change-points, psychrometrics, **SQLite SQL analytics** | `backend/eda/` |
| Integrity | SHA-256 leaves, Merkle root, hash chain, IPFS CIDv1, verification + Merkle proofs | `backend/ledger/` |
| Smart contract | `MachineHealthLedger.sol` - access control, device registry, on-chain hash-chain check, `verifyRecord` | `contracts/` |
| Dashboard | Node.js Express server + vanilla JavaScript + Chart.js, 12 pages, dark theme | `dashboard/` |
| Security lab | the 5 Assignment-03 attacks executed against the live system | `backend/security/lab.py` |
| Slides | architecture + every stage | `presentation/` |

Datasets: `data/raw/session_01_arduino_capture.txt` (71 readings) and `session_02_arduino_capture.txt`
(151 readings, includes a real humidity-saturation event) are your own Arduino IDE captures. Nothing is fabricated;
the INA219 is not operational, so electrical values are software-emulated and labelled as such.

Docs: [architecture](docs/architecture.md) · [security analysis](docs/security_threat_model.md) · [data dictionary](docs/data_dictionary.md)

Tests: `npx.cmd hardhat test` (7 Solidity tests) · `.venv\Scripts\python -m pytest -q` (16 Python tests)

