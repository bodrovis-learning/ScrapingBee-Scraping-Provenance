import argparse
import json
import os
from pathlib import Path

from provenance import utc_now
from storage import canonical_json, sha256_hex, valid_digest

ENTRY_FIELDS = {
    "sequence",
    "timestamp",
    "previous",
    "aggregate",
    "hash",
}


def entry_hash(entry: dict) -> str:
    return sha256_hex(canonical_json(entry))


def _head(entries: list[dict]) -> str | None:
    return entries[-1]["hash"] if entries else None


def _read_entry(
    line: bytes,
    sequence: int,
    previous: str | None,
) -> dict:
    if not line.endswith(b"\n"):
        raise ValueError(f"Incomplete log entry #{sequence}")

    try:
        entry = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(
            f"Invalid JSON in log entry #{sequence}"
        ) from error

    if not isinstance(entry, dict) or set(entry) != ENTRY_FIELDS:
        raise ValueError(f"Invalid fields in log entry #{sequence}")

    if type(entry["sequence"]) is not int or entry["sequence"] != sequence:
        raise ValueError(f"Sequence mismatch in log entry #{sequence}")

    if entry["previous"] != previous:
        raise ValueError(f"Previous hash mismatch in log entry #{sequence}")

    if not isinstance(entry["timestamp"], str) or not valid_digest(entry["aggregate"]):
        raise ValueError(f"Invalid metadata in log entry #{sequence}")

    payload = entry.copy()
    digest = payload.pop("hash")

    if digest != entry_hash(payload):
        raise ValueError(f"Hash mismatch in log entry #{sequence}")

    return entry


class ProvenanceLog:
    def __init__(
        self,
        path: str | Path = "provenance.jsonl",
    ):
        self.path = Path(path)

    def read(self) -> list[dict]:
        entries = []
        previous = None

        with self.path.open("rb") as file:
            for sequence, line in enumerate(file, start=1):
                entry = _read_entry(line, sequence, previous)

                entries.append(entry)
                previous = entry["hash"]

        return entries

    def append(self, aggregate_hash: str) -> dict:
        if not valid_digest(aggregate_hash):
            raise ValueError("Invalid aggregate hash")

        entries = self.read() if self.path.exists() else []

        entry = {
            "sequence": len(entries) + 1,
            "timestamp": utc_now(),
            "previous": _head(entries),
            "aggregate": aggregate_hash,
        }

        entry["hash"] = entry_hash(entry)

        self.path.parent.mkdir(parents=True, exist_ok=True)

        with self.path.open("ab") as file:
            file.write(canonical_json(entry) + b"\n")
            file.flush()
            os.fsync(file.fileno())

        return entry

    def verify(
        self,
        expected_head: str | None = None,
    ) -> list[dict]:
        entries = self.read()

        if expected_head is not None and _head(entries) != expected_head:
            raise ValueError("Log head mismatch")

        return entries


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="provenance.jsonl")
    parser.add_argument("--head")
    args = parser.parse_args()

    try:
        entries = ProvenanceLog(args.log).verify(args.head)
    except (OSError, ValueError, TypeError) as error:
        parser.exit(1, f"Verification failed: {error}\n")

    print("Log chain verified successfully")
    print(f"Entries: {len(entries)}")
    print(f"Head: {_head(entries)}")

    if args.head is None:
        print("Warning: no trusted head supplied")


if __name__ == "__main__":
    main()