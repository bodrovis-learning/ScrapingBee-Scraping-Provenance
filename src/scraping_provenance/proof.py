import argparse
import json
from pathlib import Path

from merkle import MERKLE_SCHEME, MerkleTree, verify_proof
from storage import ArtifactStore


def create_proof(
    root: str,
    index: int,
    *,
    store: ArtifactStore | None = None,
) -> dict:
    if store is None:
        store = ArtifactStore()

    event = store.get_json(root)

    if not isinstance(event, dict) or event.get("type") != "aggregate":
        raise ValueError("Expected an aggregate event")

    books = store.get_json(event["output"])

    if not isinstance(books, list) or not all(
        isinstance(book, dict) for book in books
    ):
        raise ValueError("Expected a list of book records")

    tree = MerkleTree(books)
    commitment = event["merkle"]

    if (
        not isinstance(commitment, dict)
        or type(commitment.get("size")) is not int
        or commitment != {
            "scheme": MERKLE_SCHEME,
            "root": tree.root,
            "size": len(books),
        }
    ):
        raise ValueError("Merkle commitment mismatch")

    proof = tree.proof(index)

    return {
        "scheme": MERKLE_SCHEME,
        "index": index,
        "size": len(books),
        "record": books[index],
        "proof": proof,
    }


def verify_proof_document(
    data: object,
    root: str,
    size: int,
) -> bool:
    if not isinstance(data, dict):
        return False

    if (
        data.get("scheme") != MERKLE_SCHEME
        or type(data.get("size")) is not int
        or data["size"] != size
    ):
        return False

    return verify_proof(
        data.get("record"),
        data.get("index"),
        size,
        data.get("proof"),
        root,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    create = commands.add_parser("create")
    create.add_argument("aggregate")
    create.add_argument("index", type=int)
    create.add_argument("--artifacts", default="artifacts")

    verify = commands.add_parser("verify")
    verify.add_argument("file", type=Path)
    verify.add_argument("--root", required=True)
    verify.add_argument("--size", required=True, type=int)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "create":
            result = create_proof(
                args.aggregate,
                args.index,
                store=ArtifactStore(args.artifacts),
            )

            print(json.dumps(
                result,
                indent=2,
                ensure_ascii=False,
            ))

            return

        data = json.loads(args.file.read_bytes())

        if not verify_proof_document(data, args.root, args.size):
            parser.exit(1, "Invalid Merkle proof\n")

        print("Merkle proof verified successfully")

    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()