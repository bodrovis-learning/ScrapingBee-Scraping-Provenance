import hashlib
from collections.abc import Iterator

from storage import canonical_json

MERKLE_SCHEME = "sha256-rfc9162-json-v1"
HASH_SIZE = 32


def leaf_hash(record: dict) -> bytes:
    return hashlib.sha256(
        b"\x00" + canonical_json(record)
    ).digest()


def node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _next_level(level: list[bytes]) -> list[bytes]:
    parents = [
        node_hash(level[i], level[i + 1])
        for i in range(0, len(level) - 1, 2)
    ]

    if len(level) % 2:
        parents.append(level[-1])

    return parents


def _valid_index(index: int, size: int) -> bool:
    return (
        type(index) is int
        and type(size) is int
        and 0 <= index < size
    )


def _decode_hash(value: str) -> bytes:
    if not isinstance(value, str) or len(value) != HASH_SIZE * 2:
        raise ValueError("Invalid SHA-256 digest")

    digest = bytes.fromhex(value)

    if len(digest) != HASH_SIZE:
        raise ValueError("Invalid SHA-256 digest")

    return digest


class MerkleTree:
    def __init__(self, records: list[dict]):
        self.levels = [
            [leaf_hash(record) for record in records]
        ]

        while len(self.levels[-1]) > 1:
            self.levels.append(
                _next_level(self.levels[-1])
            )

    @property
    def root(self) -> str:
        if not self.levels[0]:
            return hashlib.sha256(b"").hexdigest()

        return self.levels[-1][0].hex()

    def proof(self, index: int) -> list[str]:
        if not _valid_index(index, len(self.levels[0])):
            raise IndexError("Leaf index out of range")

        proof = []

        for level in self.levels[:-1]:
            sibling = index ^ 1

            if sibling < len(level):
                proof.append(level[sibling].hex())

            index //= 2

        return proof


def _reconstruct_root(
    record: dict,
    index: int,
    size: int,
    siblings: Iterator[str],
) -> bytes:
    current = leaf_hash(record)

    while size > 1:
        if (index ^ 1) < size:
            sibling = _decode_hash(next(siblings))

            if index % 2:
                current = node_hash(sibling, current)
            else:
                current = node_hash(current, sibling)

        index //= 2
        size = (size + 1) // 2

    return current


def verify_proof(
    record: dict,
    index: int,
    size: int,
    proof: list[str],
    root: str,
) -> bool:
    if (
        not _valid_index(index, size)
        or not isinstance(record, dict)
        or not isinstance(proof, list)
        or not isinstance(root, str)
    ):
        return False

    try:
        siblings = iter(proof)
        current = _reconstruct_root(
            record, index, size, siblings
        )

        sentinel = object()

        return (
            next(siblings, sentinel) is sentinel
            and current.hex() == root
        )

    except (StopIteration, ValueError, TypeError):
        return False