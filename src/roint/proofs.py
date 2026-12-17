"""Check ROInt data yourself: Merkle proofs of uploads, on-chain commitments, and dataset hashes."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from typing import Any, Dict, Iterable, Optional

from .client import __version__, _http_url

AGUNG_RPC = "https://wss-async-agung.peaq.xyz"


def verify_merkle_proof(leaf_hex: str, path: Iterable[Dict[str, Any]], root_hex: str) -> bool:
    """
    Walks a proof from a leaf (an upload hash) to the root, exactly as the network seals batches:
    each step is ``sha256(node || sibling)`` when the sibling is on the right, else ``sha256(sibling || node)``.
    """
    node = bytes.fromhex(leaf_hex)
    for step in path:
        sibling = bytes.fromhex(step["sibling"])
        node = hashlib.sha256(node + sibling if step["right"] else sibling + node).digest()
    return node.hex() == root_hex.lower().removeprefix("0x")


def anchor_payload(root_hex: str) -> str:
    """The data of the transaction that commits a batch root."""
    return f"ROINT-ANCHOR:v1:{root_hex}"


def dataset_payload(day: str, sha256_hex: str, cid: Optional[str] = None) -> str:
    """The data of the transaction that commits a daily dataset (v2 adds the IPFS CID)."""
    return f"ROINT-DATASET:v2:{day}:{sha256_hex}:{cid}" if cid else f"ROINT-DATASET:v1:{day}:{sha256_hex}"


def transaction_data(tx_hash: str, rpc_url: str = AGUNG_RPC, timeout: float = 15.0) -> str:
    """The data (input) of a Peaq transaction, decoded as text."""
    request = urllib.request.Request(
        _http_url(rpc_url),
        data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [tx_hash]}).encode(),
        # Public RPCs often refuse urllib's default User-Agent (403), so name ourselves.
        headers={"Content-Type": "application/json", "User-Agent": f"roint-python/{__version__}"},
    )
    # nosemgrep: dynamic-urllib-use-detected -- rpc_url is checked to be http(s) above
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read()).get("result")
    if not result:
        raise ValueError(f"Transaction {tx_hash} not found.")
    return bytes.fromhex(result["input"][2:]).decode("utf-8", errors="replace")


def verify_upload(upload: Dict[str, Any], rpc_url: Optional[str] = AGUNG_RPC) -> bool:
    """
    True if ``upload`` (from :meth:`roint.Client.upload`) is in its batch's Merkle root and, unless
    ``rpc_url`` is None, that root is the data of its Peaq transaction.
    """
    proof = upload.get("proof")
    if not proof:
        return False
    if not verify_merkle_proof(upload["hash"], proof["path"], proof["root"]):
        return False
    if rpc_url is None:
        return True
    if not proof.get("txHash"):
        return False
    return transaction_data(proof["txHash"], rpc_url) == anchor_payload(proof["root"])


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_dataset_file(path: str, sha256_hex: str) -> bool:
    """True if the file at ``path`` is byte-identical to the published (on-chain) dataset."""
    return sha256_file(path) == sha256_hex.lower()
