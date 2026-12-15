# Data dictionary - data/readings.csv

| Column | Source | Meaning |
|---|---|---|
| record_id | backend | `<boot_id>-<seq>` (live) or `<session>-<n>` (historical) |
| session_id | backend | one ESP32 boot = one session (`live-…`, `replay-…`, or the historical capture name) |
| device_id, boot_id, seq, ts_ms | ESP32 (signed) | identity, boot session, sequence, uptime in ms |
| received_at, transport, auth | backend | arrival time (UTC), path (mqtt-wifi / mqtt-via-serial-gateway / …), `hmac_sha256_verified` |
| temp_C, humidity_pct | DHT22 (real, signed) | °C, % RH |
| sound, sound_avg | KY-038 (real, signed) | peak-to-peak and mean ADC over a 100 ms window |
| load_state, label | ESP32 (real, signed) | MOSFET state; push-button operator label (1 = abnormal) |
| edge_ready, edge_flag, edge_score, edge_feat | ESP32 Edge AI (signed) | calibrated?, anomaly?, max \|z\|, driving feature |
| fw | ESP32 | firmware version (`replay-sim/…` marks the replay device) |
| pot_resistance_ohm, busV, current_mA, power_mW | backend | **software-emulated** from the virtual potentiometer |
| electrical_source | backend | `backend_virtual` (live) / `firmware_sim_legacy` (old captures) |
| fault_injected | backend | 1 while the virtual short-circuit demo is active |
| ml_score, ml_flag, elec_ml_score, elec_ml_flag | laptop ML | derived; **excluded** from the integrity hash (may be recomputed) |
| batch_id | ledger | batch the record was sealed into |

All columns except the derived ML columns and batch_id are part of the canonical record hashed into the Merkle tree.
