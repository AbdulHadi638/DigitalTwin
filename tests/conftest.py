import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """Point every data path at a temporary folder and keep the blockchain/IPFS offline."""
    from backend import config as C
    paths = {"DATA": tmp_path, "STATE": tmp_path / "state", "ARCHIVE": tmp_path / "archive",
             "IPFS_LOCAL": tmp_path / "ipfs", "MODELS": tmp_path / "models", "READINGS_CSV": tmp_path / "readings.csv",
             "EVENTS_LOG": tmp_path / "events.jsonl", "LEDGER_JSON": tmp_path / "ledger.json",
             "DEPLOYMENT_JSON": tmp_path / "no-deployment.json", "SECURITY_DIR": tmp_path / "sec"}
    for k, v in paths.items():
        monkeypatch.setattr(C, k, v)
        if k in ("STATE", "ARCHIVE", "IPFS_LOCAL", "MODELS", "SECURITY_DIR"):
            v.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(C, "IPFS_API", "http://127.0.0.1:9")  # unreachable -> local CAS
    from backend.ledger import batcher, ipfs
    monkeypatch.setattr(batcher, "_PENDING", tmp_path / "state" / "pending.json")
    ipfs._cache.update(t=1e18, v=False)
    return tmp_path
