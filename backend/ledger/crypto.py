"""Hashing primitives shared by batching and verification.

* leaf      = SHA-256(canonical record JSON)
* Merkle    = pairwise SHA-256 with SORTED pairs (matches MachineHealthLedger.verifyRecord);
              an odd node is promoted unchanged to the next level
* batchHash = SHA-256(merkleRoot || previousHash)  (recomputed on-chain)
* CID       = CIDv1, raw codec, sha2-256, base32 - identical to
              `ipfs add --cid-version=1 --raw-leaves` for files below the chunk size
"""
from __future__ import annotations

import base64
import hashlib

ZERO32 = b"\x00" * 32


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def hx(b: bytes) -> str:
    return "0x" + b.hex()


def unhx(s: str) -> bytes:
    return bytes.fromhex(s[2:] if s.startswith("0x") else s)


def _pair(a: bytes, b: bytes) -> bytes:
    return sha256(a + b) if a < b else sha256(b + a)


def merkle_root(leaves: list[bytes]) -> bytes:
    if not leaves:
        return ZERO32
    level = list(leaves)
    while len(level) > 1:
        level = [(_pair(level[i], level[i + 1]) if i + 1 < len(level) else level[i])
                 for i in range(0, len(level), 2)]
    return level[0]


def merkle_proof(leaves: list[bytes], index: int) -> list[bytes]:
    proof, level, idx = [], list(leaves), index
    while len(level) > 1:
        sib = idx ^ 1
        if sib < len(level):
            proof.append(level[sib])
        level = [(_pair(level[i], level[i + 1]) if i + 1 < len(level) else level[i])
                 for i in range(0, len(level), 2)]
        idx //= 2
    return proof


def verify_proof(leaf: bytes, proof: list[bytes], root: bytes) -> bool:
    h = leaf
    for p in proof:
        h = _pair(h, p)
    return h == root


def batch_hash(root: bytes, previous: bytes) -> bytes:
    return sha256(root + previous)


def cid_v1_raw(data: bytes) -> str:
    multihash = bytes([0x12, 0x20]) + sha256(data)
    cid = bytes([0x01, 0x55]) + multihash  # version 1, codec raw (0x55)
    return "b" + base64.b32encode(cid).decode().lower().rstrip("=")
