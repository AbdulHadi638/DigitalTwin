# Assignment 03 - Security analysis

## Task 1 - Vulnerabilities in the original project
| # | Vulnerability | Where | Impact |
|---|---|---|---|
| V1 | Unauthenticated telemetry - any device can publish to the topic | MQTT / serial | fake machine-health data, false alarms or hidden faults |
| V2 | Replay of captured packets | MQTT | stale data presented as current |
| V3 | In-transit modification | network / gateway | falsified readings |
| V4 | Silent edits/deletions of the stored dataset | CSV/JSON on the laptop | corrupted history, misleading EDA/ML |
| V5 | Archive substitution | off-chain storage | evidence replaced |
| V6 | Unauthorized writes to the ledger | blockchain | fake commitments |
| V7 | History rewriting / reordering | ledger | broken audit trail |
| V8 | Unauthenticated remote control of the machine (old firmware accepted '1'/'0' on serial) | downlink | load switched by anyone |

## Task 2 - Mechanisms
| Vulnerability | Mechanism |
|---|---|
| V1, V3 | HMAC-SHA256 over a canonical message with a per-device secret; registered-device list; physical range validation |
| V2 | boot_id (random per power-up, HMAC-covered) + strictly increasing seq + uptime-based freshness window (30 s); superseded boot sessions rejected |
| V4 | SHA-256 per record → Merkle root anchored on-chain; verifier pinpoints record + field; on-chain `verifyRecord()` Merkle proofs |
| V5 | archive SHA-256 + IPFS CIDv1 content addressing stored on-chain |
| V6 | Solidity `onlyWriter` / `onlyOwner` access control; device registry |
| V7 | contract enforces `batchId == latest+1`, `previousHash == lastBatchHash` and recomputes `batchHash = sha256(root‖prev)` |
| V8 | downlink commands HMAC-signed, bound to the device's current boot_id and a monotonic counter |

## Task 3/4 - Implementation & integration
`contracts/MachineHealthLedger.sol`, `backend/security/*`, `backend/ledger/*`, `firmware/esp32_digital_twin/secure_link.h`,
integrated into the live ingestion pipeline (`backend/ingest/pipeline.py`) and the dashboard.

## Task 5 - Demonstration (repeatable)
| Test | Run | Expected / observed |
|---|---|---|
| Modify a historical CSV record | Security Lab #1, or Verification page "Edit a record" | verification fails, batch + record + field pinpointed |
| Resubmit an old MQTT message | Security Lab #2 (republishes the last genuine message through the broker) | rejected: replayed/duplicate sequence |
| Send an incorrect HMAC | Security Lab #3 | rejected: HMAC mismatch |
| Unauthorized wallet | Security Lab #4 (Hardhat account #7) | revert `Not authorized writer` |
| Change previous batch hash | Security Lab #5 | revert `Previous hash mismatch` |
Automated: `python -m pytest -q` (16 tests) and `npx hardhat test` (7 tests). Results JSON: `reports/security/security_tests.json`.
