import json
from pathlib import Path

from provenance_log import entry_hash
from storage import canonical_json

path = Path("provenance.jsonl")

entries = [
    json.loads(line)
    for line in path.read_bytes().splitlines()
]

# Rewrite historical metadata
entries[0]["timestamp"] = "2000-01-01T00:00:00+00:00"

# Recompute the entire hash chain
previous = None

for entry in entries:
    entry.pop("hash")
    entry["previous"] = previous
    entry["hash"] = entry_hash(entry)

    previous = entry["hash"]

path.write_bytes(
    b"".join(
        canonical_json(entry) + b"\n"
        for entry in entries
    )
)