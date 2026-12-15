"""Python Web3.py client for the MachineHealthLedger contract on the local Hardhat chain."""
from __future__ import annotations

import json
import threading

from web3 import Web3
from web3.exceptions import ContractLogicError

from .. import config as C
from .crypto import sha256, hx, unhx

_lock = threading.RLock()


class Chain:
    def __init__(self):
        self.w3 = None
        self.contract = None
        self.dep: dict = {}
        self._dep_mtime = None

    # -------------------------------------------------------------- connection
    def connect(self) -> bool:
        with _lock:
            try:
                if not C.DEPLOYMENT_JSON.exists():
                    return False
                mt = C.DEPLOYMENT_JSON.stat().st_mtime
                if self.contract is not None and mt == self._dep_mtime and self.w3.is_connected():
                    return True
                self.dep = json.loads(C.DEPLOYMENT_JSON.read_text())
                self.w3 = Web3(Web3.HTTPProvider(self.dep.get("rpcUrl", C.CHAIN_RPC), request_kwargs={"timeout": 5}))
                if not self.w3.is_connected():
                    self.contract = None
                    return False
                addr = Web3.to_checksum_address(self.dep["address"])
                if self.w3.eth.get_code(addr) in (b"", b"\x00"):
                    self.contract = None  # chain restarted but contract not yet redeployed
                    return False
                self.contract = self.w3.eth.contract(address=addr, abi=self.dep["abi"])
                self._dep_mtime = mt
                return True
            except Exception:
                self.contract = None
                return False

    @property
    def online(self) -> bool:
        return self.connect()

    def deployment_id(self) -> str:
        return f"{self.dep.get('address')}@{self.dep.get('deployedAt')}"

    def device_hash(self, device_id: str) -> bytes:
        return sha256(device_id.encode())

    # -------------------------------------------------------------- reads
    def latest(self) -> tuple[int, str]:
        with _lock:
            return int(self.contract.functions.latestBatchId().call()), hx(self.contract.functions.lastBatchHash().call())

    def get_batch(self, batch_id: int) -> dict | None:
        with _lock:
            try:
                b = self.contract.functions.getBatch(batch_id).call()
            except Exception:
                return None
        keys = ["deviceHash", "merkleRoot", "previousHash", "batchHash", "archiveSha256", "ipfsCid",
                "recordCount", "firstSeq", "lastSeq", "anchoredAt", "writer"]
        out = dict(zip(keys, b))
        for k in ("deviceHash", "merkleRoot", "previousHash", "batchHash", "archiveSha256"):
            out[k] = hx(out[k])
        return out

    def verify_record(self, batch_id: int, leaf: bytes, proof: list[bytes]) -> bool:
        with _lock:
            return bool(self.contract.functions.verifyRecord(batch_id, leaf, proof).call())

    def status(self) -> dict:
        if not self.connect():
            return {"online": False}
        try:
            latest, last = self.latest()
            return {"online": True, "address": self.dep["address"], "writer": self.dep["writer"],
                    "owner": self.dep["owner"], "chainId": self.dep["chainId"], "block": self.w3.eth.block_number,
                    "latestBatchId": latest, "lastBatchHash": last, "deployedAt": self.dep.get("deployedAt")}
        except Exception as e:
            return {"online": False, "error": str(e)}

    # -------------------------------------------------------------- writes
    def anchor(self, e: dict, sender: str | None = None) -> dict:
        """Submit anchorBatch for ledger entry e. Raises ContractLogicError on revert."""
        with _lock:
            sender = sender or self.dep["writer"]
            fn = self.contract.functions.anchorBatch(
                int(e["batch_id"]), self.device_hash(e["device_id"]), unhx(e["merkle_root"]),
                unhx(e["previous_hash"]), unhx(e["batch_hash"]), unhx(e["archive_sha256"]),
                e["cid"], int(e["record_count"]), int(e["first_seq"]) & 0xFFFFFFFF, int(e["last_seq"]) & 0xFFFFFFFF,
            )
            tx = fn.transact({"from": Web3.to_checksum_address(sender)})
            rcpt = self.w3.eth.wait_for_transaction_receipt(tx, timeout=15)
            return {"tx_hash": hx(bytes(tx)), "block": rcpt.blockNumber, "gas_used": rcpt.gasUsed,
                    "status": rcpt.status}

    def accounts(self) -> list[str]:
        with _lock:
            return list(self.w3.eth.accounts)


chain = Chain()


def revert_reason(exc: Exception) -> str:
    if isinstance(exc, ContractLogicError):
        msg = str(exc.message if hasattr(exc, "message") else exc)
    else:
        msg = str(exc)
    for marker in ("reverted with reason string '", "execution reverted: "):
        if marker in msg:
            return msg.split(marker, 1)[1].rstrip("'\")")
    return msg
