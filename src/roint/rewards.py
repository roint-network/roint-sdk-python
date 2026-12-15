"""Rebuild and verify tROINT reward roots (OpenZeppelin StandardMerkleTree leaves over cumulative totals).

Needs keccak-256: ``pip install "roint[rewards]"`` (pycryptodome).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple


def _keccak(data: bytes) -> bytes:
    try:
        from Crypto.Hash import keccak  # type: ignore[import-not-found]
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ImportError('Reward trees need keccak-256: pip install "roint[rewards]"') from error
    return keccak.new(digest_bits=256, data=data).digest()


def _address(account: str) -> bytes:
    value = account.lower().removeprefix("0x")
    if len(value) != 40:
        raise ValueError(f"Not an address: {account}")
    return bytes.fromhex(value)


def reward_leaf(account: str, cumulative: int) -> str:
    """keccak256(bytes.concat(keccak256(abi.encode(address, uint256)))) as 0x-hex."""
    encoded = b"\x00" * 12 + _address(account) + int(cumulative).to_bytes(32, "big")
    return "0x" + _keccak(_keccak(encoded)).hex()


def _pair(a: str, b: str) -> str:
    left, right = (a, b) if int(a, 16) < int(b, 16) else (b, a)
    return "0x" + _keccak(bytes.fromhex(left[2:]) + bytes.fromhex(right[2:])).hex()


@dataclass
class RewardTree:
    entries: List[Tuple[str, int]]
    layers: List[List[str]]

    @property
    def root(self) -> str:
        return self.layers[-1][0] if self.layers and self.layers[-1] else "0x" + "0" * 64

    @property
    def total(self) -> int:
        return sum(amount for _, amount in self.entries)

    def proof(self, account: str) -> Optional[List[str]]:
        index = next((i for i, (address, _) in enumerate(self.entries) if address == account.lower()), -1)
        if index < 0:
            return None
        out = []
        for level in self.layers[:-1]:
            sibling = index ^ 1
            if sibling < len(level):
                out.append(level[sibling])
            index >>= 1
        return out


def build_reward_tree(entries: Iterable[Dict[str, object]]) -> RewardTree:
    """
    Rebuilds a published reward tree from ``Client.reward_epoch(n)["entries"]`` exactly as the
    network does: zero totals dropped, sorted by address, sorted-pair hashing.
    """
    rows = sorted(((str(entry["account"]).lower(), int(str(entry["cumulative"]))) for entry in entries if int(str(entry["cumulative"])) > 0), key=lambda row: row[0])
    layers = [[reward_leaf(account, amount) for account, amount in rows]]
    while len(layers[-1]) > 1:
        previous = layers[-1]
        layers.append([_pair(previous[i], previous[i + 1]) if i + 1 < len(previous) else previous[i] for i in range(0, len(previous), 2)])
    return RewardTree(rows, layers)


def verify_reward_proof(root: str, account: str, cumulative: int, proof: Iterable[str]) -> bool:
    node = reward_leaf(account, cumulative)
    for sibling in proof:
        node = _pair(node, sibling)
    return node == root.lower()
