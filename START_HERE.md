# START HERE - run the whole digital twin, step by step (Windows)

Everything below is typed in **PowerShell** inside the project folder. Your PowerShell blocks `.ps1`
scripts, so this guide never needs them (use `npm.cmd` / `npx.cmd`, and call `.venv\Scripts\python` directly).

---------------------------------------------------------------------------------------------------
## 0. What you need (already on your laptop)
* Python 3.11  (`py -3.11 --version`)       * Node.js 18+ (`node --version`)
* Arduino IDE 2 (for flashing)               * USB **data** cable for the ESP32

## 1. Unzip
Unzip to a short path without spaces, e.g. `C:\DigitalTwin`, then:
```powershell
cd C:\DigitalTwin
```

## 2. One-time setup (≈ 3-5 min, needs internet once)
```powershell
py -3.11 setup_once.py
```
It installs the Node packages (Hardhat, MQTT broker, dashboard), creates `.venv` with the Python
packages, compiles + tests the smart contract (7 tests) and runs the Python tests (16 tests).
You should end with **"Setup complete."**

## 3. Flash the ESP32 firmware (once, and after any change to `config.h`)
1. Arduino IDE → *File → Preferences → Additional boards manager URLs*:
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
   then *Tools → Board → Boards Manager* → install **esp32 by Espressif Systems**.
   *(Already installed on this laptop by the build.)*
2. *Library Manager* → install **DHT sensor library**, **Adafruit Unified Sensor**, **Adafruit INA219**,
   **PubSubClient** (by Nick O'Leary). *(Already installed on this laptop by the build.)*
3. *File → Open* → `C:\DigitalTwin\firmware\esp32_digital_twin\esp32_digital_twin.ino`
4. *Tools → Board* → **ESP32 Dev Module**; *Tools → Port* → your ESP32's COM port.
5. Click **Upload** (hold the BOOT button on the board if the upload waits at "Connecting…").
6. Optional check: open the Serial Monitor at **115200** - you should see
   `=== Digital Twin firmware dt-2.0 ...`, `HMAC-SHA256 self-test: OK`, the I²C scan, then lines beginning with `TLM {...}` every 2 s.
7. **Close the Serial Monitor** (only one program can use the COM port; the gateway needs it).

`config.h` defaults: USB mode (Wi-Fi off), secret `change-me-dt-secret-2026` (same as `.env`). No edit needed for USB.

## 4. Start everything (every time)
ESP32 plugged in by USB:
```powershell
.venv\Scripts\python launch.py --gateway
```
This starts, in order: MQTT broker → (IPFS if installed) → Hardhat blockchain → contract deployment →
FastAPI backend → Node.js dashboard → USB serial gateway, then opens **http://127.0.0.1:3000**.
First start also imports your two real Arduino captures (222 readings), anchors them on-chain, trains the
ML models and generates the EDA (≈ 30 s - watch the Activity feed).
If the COM port is not found automatically: `.venv\Scripts\python launch.py --gateway COM5` (see Device Manager → Ports).

**No hardware / ESP32 not with you?**  `.venv\Scripts\python launch.py --replay` starts a *virtual* ESP32 that
replays your real recorded session through the full secure pipeline (records are tagged `replay-sim`).

Stop everything: **Ctrl + C** in that window.

## 5. Demo script (≈ 10 minutes) - show every stage working
| # | Do this | You will see |
|---|---|---|
| 1 | Overview page | ESP32 ONLINE, the twin diagram mirrors your circuit; pipeline stages light up every 2 s |
| 2 | Wait ~30 s | Edge AI goes from *calibrating* to *normal* (Edge AI page) |
| 3 | **Breathe on / cup your hand around the DHT22** | humidity + temperature rise → Edge AI anomaly on the ESP32 (buzzer beeps), laptop ML flags it, events in the Activity feed |
| 4 | **Clap / tap near the KY-038** | sound spike on Live Monitoring |
| 5 | **Hold the push-button** | twin shows *PRESSED*, readings get `label = 1` (manual ground truth for ML) |
| 6 | Move the **R pot** slider (top right) | current/power change on Live Monitoring and in the twin; load OFF ⇒ 0 mA |
| 7 | IoT Device → *Load ON / OFF / Auto* | the real MOSFET switches - the command was HMAC-signed and verified by the ESP32 |
| 8 | Blockchain page | every 10 readings a batch is sealed → IPFS CID → anchored on-chain (tx, block, hash chain) |
| 9 | Verification → *Verify* | **INTACT**; then *Edit a record* → *Verify* ⇒ **TAMPERING DETECTED** with the exact record/field; *Restore* |
| 10 | Data History → click any row | Merkle proof verified by the smart contract's `verifyRecord()` |
| 11 | Security Lab → *Run all 5 attacks* | 5/5 blocked: CSV edit, replay, bad HMAC, unauthorized wallet, forged previous hash |
| 12 | Machine Learning → *Inject virtual short-circuit* (after ~30 live readings) | electrical-profile model flags it |
| 13 | EDA & SQL → *Re-run EDA*; ML → *Retrain* | new session included in figures, SQL tables and evaluation |

## 6. Optional extras
**Wi-Fi instead of USB** - edit `firmware/esp32_digital_twin/config.h`:
`WIFI_SSID`, `WIFI_PASS` (2.4 GHz; a phone hotspot or *Windows Mobile Hotspot* works) and `MQTT_HOST` = the
laptop's IPv4 on that network (`ipconfig`; Windows hotspot is usually `192.168.137.1`). Re-upload, then run
`.venv\Scripts\python launch.py` (no `--gateway`). Allow Python/Node through Windows Firewall when asked
(port 1883). If Wi-Fi drops, the ESP32 automatically falls back to USB serial.

**Real IPFS node** - install Kubo (https://docs.ipfs.tech/install/command-line/), make sure `ipfs` is on PATH;
`launch.py` starts `ipfs daemon --init` and archives are added + pinned with the *same* CIDs.

**Mosquitto** - if installed (`C:\Program Files\mosquitto`), `launch.py` uses it with `config/mosquitto.conf`;
otherwise the built-in Aedes broker (same port/topics) is used.

**Change the secret** (recommended before presenting): set the same value in `.env` (`DEVICE_SECRET`) and
`config.h` (`DEVICE_SECRET`), re-upload.

**Fresh start**: `.venv\Scripts\python launch.py --gateway --reset` (wipes generated data, re-imports the captures).

## 7. Troubleshooting
| Symptom | Fix |
|---|---|
| `running scripts is disabled` | use `npm.cmd`/`npx.cmd` and `.venv\Scripts\python ...` (never `Activate.ps1`) |
| Gateway: *could not open port* | close the Arduino Serial Monitor / other program using the COM port |
| No COM port | use a data (not charge-only) USB cable; install the CP210x or CH340 driver |
| ESP32 shows `! DHT read failed` | check DHT22 wiring on GPIO4 (data needs a pull-up; most modules have one) |
| Backend rejects with `bad_hmac` | `DEVICE_SECRET` in `.env` and `config.h` differ - make them equal and re-upload |
| Dashboard shows *Backend not reachable* | look at `logs/backend.log` |
| Port 8545/1883/8000/3000 already in use | an old run is still alive - close it (Task Manager → node/python) |

Logs of every service: `logs\*.log`.  API docs: http://127.0.0.1:8000/docs
