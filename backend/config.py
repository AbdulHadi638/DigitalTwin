"""Central configuration. Values come from .env (see .env.example) with safe defaults."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


# ---- device identity / security
DEVICE_ID = _env("DEVICE_ID", "ESP32-MHM-001")
DEVICE_TOPIC = _env("DEVICE_TOPIC", "esp32-01")
DEVICE_SECRET = _env("DEVICE_SECRET", "change-me-dt-secret-2026")  # must match firmware/config.h
FRESHNESS_TOLERANCE_S = float(_env("FRESHNESS_TOLERANCE_S", "30"))

# ---- network services
API_HOST = _env("API_HOST", "127.0.0.1")
API_PORT = int(_env("API_PORT", "8000"))
DASHBOARD_PORT = int(_env("DASHBOARD_PORT", "3000"))
MQTT_HOST = _env("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(_env("MQTT_PORT", "1883"))
MQTT_USER = _env("MQTT_USER", "")
MQTT_PASS = _env("MQTT_PASS", "")
IPFS_API = _env("IPFS_API", "http://127.0.0.1:5001")
CHAIN_RPC = _env("CHAIN_RPC", "http://127.0.0.1:8545")

# ---- virtual electrical subsystem (INA219 is not operational)
SUPPLY_V = float(_env("SUPPLY_V", "3.29"))
SERIES_R_OHM = float(_env("SERIES_R_OHM", "220"))
POT_MIN_OHM, POT_MAX_OHM = 1000.0, 10000.0
FAULT_R_OHM = 0.0  # "short-circuit" fault injection removes the potentiometer from the path

# ---- integrity batching
BATCH_SIZE = int(_env("BATCH_SIZE", "10"))

# ---- edge AI defaults (mirrors firmware/edge_ai.h)
EDGE_THRESHOLD = float(_env("EDGE_THRESHOLD", "3.5"))

# ---- paths
DATA = ROOT / "data"
RAW = DATA / "raw"
STATE = DATA / "state"
ARCHIVE = DATA / "archive"
IPFS_LOCAL = DATA / "ipfs_local"
MODELS = DATA / "models"
READINGS_CSV = DATA / "readings.csv"
EVENTS_LOG = DATA / "events.jsonl"
LEDGER_JSON = DATA / "ledger.json"
REPORTS = ROOT / "reports"
EDA_DIR = REPORTS / "eda"
ML_DIR = REPORTS / "ml"
SECURITY_DIR = REPORTS / "security"
DEPLOYMENT_JSON = ROOT / "blockchain" / "deployment.json"

for p in (DATA, RAW, STATE, ARCHIVE, IPFS_LOCAL, MODELS, REPORTS, EDA_DIR, ML_DIR, SECURITY_DIR):
    p.mkdir(parents=True, exist_ok=True)


def topic(kind: str, device_topic: str = DEVICE_TOPIC) -> str:
    return f"machine/{device_topic}/{kind}"
