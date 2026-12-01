import argparse
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from provenance_log import ProvenanceLog
from storage import canonical_json, valid_digest

PRIVATE_KEY = Path("private.key")
PUBLIC_KEY = Path("public.key")

CHECKPOINT_TYPE = "scraping-provenance-checkpoint-v1"
CHECKPOINT_FIELDS = {"type", "sequence", "head", "signature"}
SIGNATURE_SIZE = 64


def _write_new_file(
    path: Path,
    content: bytes,
    mode: int = 0o644,
) -> None:
    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        mode,
    )

    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def generate_keys(
    private_key: Path = PRIVATE_KEY,
    public_key: Path = PUBLIC_KEY,
) -> None:
    private = Ed25519PrivateKey.generate()
    public = private.public_key()

    _write_new_file(
        private_key,
        private.private_bytes_raw(),
        0o600,
    )

    try:
        _write_new_file(
            public_key,
            public.public_bytes_raw(),
        )
    except BaseException:
        private_key.unlink(missing_ok=True)
        raise


def create_checkpoint(
    *,
    log: ProvenanceLog | None = None,
    private_key: Path = PRIVATE_KEY,
) -> dict:
    if log is None:
        log = ProvenanceLog()

    entries = log.read()

    if not entries:
        raise ValueError("Cannot sign an empty log")

    payload = {
        "type": CHECKPOINT_TYPE,
        "sequence": len(entries),
        "head": entries[-1]["hash"],
    }

    private = Ed25519PrivateKey.from_private_bytes(
        private_key.read_bytes()
    )

    signature = private.sign(canonical_json(payload))

    return {
        **payload,
        "signature": signature.hex(),
    }


def _decode_checkpoint(
    checkpoint: object,
) -> tuple[dict, bytes]:
    if (
        not isinstance(checkpoint, dict)
        or set(checkpoint) != CHECKPOINT_FIELDS
    ):
        raise ValueError("Invalid checkpoint fields")

    if checkpoint["type"] != CHECKPOINT_TYPE:
        raise ValueError("Unsupported checkpoint type")

    sequence = checkpoint["sequence"]

    if type(sequence) is not int or sequence < 1:
        raise ValueError("Invalid checkpoint sequence")

    if not valid_digest(checkpoint["head"]):
        raise ValueError("Invalid checkpoint head")

    payload = checkpoint.copy()
    encoded = payload.pop("signature")

    if (
        not isinstance(encoded, str)
        or len(encoded) != SIGNATURE_SIZE * 2
    ):
        raise ValueError("Invalid signature format")

    signature = bytes.fromhex(encoded)

    if len(signature) != SIGNATURE_SIZE:
        raise ValueError("Invalid signature length")

    return payload, signature


def verify_signature(
    checkpoint: object,
    public_key: Path = PUBLIC_KEY,
) -> dict:
    payload, signature = _decode_checkpoint(checkpoint)

    public = Ed25519PublicKey.from_public_bytes(
        public_key.read_bytes()
    )

    public.verify(signature, canonical_json(payload))

    return payload


def _verify_log(
    payload: dict,
    log: ProvenanceLog,
) -> None:
    entries = log.read()
    sequence = payload["sequence"]

    if len(entries) < sequence:
        raise ValueError("Log has been truncated")

    if entries[sequence - 1]["hash"] != payload["head"]:
        raise ValueError("Log history has been rewritten")


def verify_checkpoint(
    checkpoint: object,
    public_key: Path = PUBLIC_KEY,
    *,
    log: ProvenanceLog | None = None,
) -> None:
    if log is None:
        log = ProvenanceLog()

    payload = verify_signature(checkpoint, public_key)

    _verify_log(payload, log)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=["keygen", "sign", "verify"],
    )

    parser.add_argument(
        "file",
        nargs="?",
        type=Path,
        default=Path("checkpoint.json"),
    )

    parser.add_argument(
        "--public-key",
        type=Path,
        default=PUBLIC_KEY,
    )

    parser.add_argument(
        "--private-key",
        type=Path,
        default=PRIVATE_KEY,
    )

    parser.add_argument(
        "--log",
        type=Path,
        default=Path("provenance.jsonl"),
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    log = ProvenanceLog(args.log)

    try:
        match args.command:
            case "keygen":
                generate_keys(
                    args.private_key,
                    args.public_key,
                )
                print("Keys generated successfully")

            case "sign":
                checkpoint = create_checkpoint(
                    log=log,
                    private_key=args.private_key,
                )

                _write_new_file(
                    args.file,
                    canonical_json(checkpoint),
                )

                print(f"Checkpoint saved: {args.file}")

            case "verify":
                checkpoint = json.loads(
                    args.file.read_bytes()
                )

                verify_checkpoint(
                    checkpoint,
                    args.public_key,
                    log=log,
                )

                print("Checkpoint verified successfully")

    except InvalidSignature:
        parser.exit(1, "Invalid checkpoint signature\n")
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Verification failed: {error}\n")


if __name__ == "__main__":
    main()