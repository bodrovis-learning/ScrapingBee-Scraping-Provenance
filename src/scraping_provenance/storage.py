import hashlib
import json
import os
import tempfile
from pathlib import Path


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def valid_digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def canonical_json(data: dict | list) -> bytes:
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _publish_artifact(path: Path, content: bytes) -> None:
    fd, name = tempfile.mkstemp(
        dir=path.parent,
        prefix=".tmp-",
    )
    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())

        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class ArtifactStore:
    def __init__(self, root: str | Path = "artifacts"):
        self.root = Path(root)

    def put(self, content: bytes) -> str:
        digest = sha256_hex(content)
        path = self.path_for(digest)

        if path.exists():
            self.get(digest)
            return digest

        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            _publish_artifact(path, content)
        except FileExistsError:
            self.get(digest)

        return digest

    def get(self, digest: str) -> bytes:
        content = self.path_for(digest).read_bytes()

        if sha256_hex(content) != digest:
            raise ValueError(
                f"Artifact integrity check failed: {digest}"
            )

        return content

    def put_json(self, data: dict | list) -> str:
        return self.put(canonical_json(data))

    def get_json(self, digest: str) -> dict | list:
        return json.loads(self.get(digest))

    def path_for(self, digest: str) -> Path:
        if not valid_digest(digest):
            raise ValueError("Invalid SHA-256 digest")

        return self.root / "sha256" / digest[:2] / digest[2:]