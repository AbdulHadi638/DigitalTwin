"""IPFS off-chain archive storage.

Uses a local IPFS Kubo node (http://127.0.0.1:5001) when it is running: the batch
file is added with CIDv1/raw-leaves and pinned. If Kubo is not running, the same
bytes are stored in a local content-addressed folder (data/ipfs_local/<cid>) under
the *identical* CID, so verification works the same way and archives can be
pushed to a real node later (`python -m tools.ipfs_sync`).
"""
from __future__ import annotations

import requests

from .. import config as C
from .crypto import cid_v1_raw

_TIMEOUT = 4


_cache = {"t": 0.0, "v": False}


def kubo_online() -> bool:
    import time
    if time.time() - _cache["t"] < 10:
        return _cache["v"]
    try:
        v = requests.post(f"{C.IPFS_API}/api/v0/id", timeout=1.0).ok
    except Exception:
        v = False
    _cache.update(t=time.time(), v=v)
    return v


def mode() -> str:
    return "kubo" if kubo_online() else "local-cas"


def add(data: bytes) -> tuple[str, str]:
    """Store bytes; returns (cid, mode)."""
    cid = cid_v1_raw(data)
    (C.IPFS_LOCAL / cid).write_bytes(data)  # always keep a local replica
    if kubo_online():
        try:
            r = requests.post(
                f"{C.IPFS_API}/api/v0/add",
                params={"cid-version": 1, "raw-leaves": "true", "pin": "true", "chunker": "size-1048576"},
                files={"file": ("batch.json", data)}, timeout=_TIMEOUT,
            )
            r.raise_for_status()
            kubo_cid = r.json()["Hash"]
            if kubo_cid != cid:
                raise RuntimeError(f"Kubo CID {kubo_cid} != locally computed {cid}")
            return cid, "kubo"
        except Exception:
            pass
    return cid, "local-cas"


def cat(cid: str) -> tuple[bytes | None, str]:
    if kubo_online():
        try:
            r = requests.post(f"{C.IPFS_API}/api/v0/cat", params={"arg": cid}, timeout=_TIMEOUT)
            if r.ok:
                return r.content, "kubo"
        except Exception:
            pass
    p = C.IPFS_LOCAL / cid
    return (p.read_bytes(), "local-cas") if p.exists() else (None, "missing")
