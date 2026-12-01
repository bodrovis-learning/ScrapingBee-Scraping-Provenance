import argparse
from collections.abc import Iterator

from aggregation import (
    AGGREGATE_OPERATION,
    ParsedPage,
    aggregate_pages,
)
from book_parser import parse_page
from merkle import MERKLE_SCHEME, MerkleTree
from provenance import PARSER_NAME, PARSER_VERSION, SCHEMA_VERSION
from storage import ArtifactStore

EventOutput = bytes | list[dict]
VerifiedEvent = tuple[dict, EventOutput]


class VerificationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


class LineageVerifier:
    def __init__(self, store: ArtifactStore):
        self.store = store
        self.verified: dict[str, VerifiedEvent] = {}

    def verify_event(self, digest: str) -> VerifiedEvent:
        if digest in self.verified:
            return self.verified[digest]

        event = self.store.get_json(digest)

        if not isinstance(event, dict):
            raise VerificationError("Expected an event object")

        require(
            event["schema_version"] == SCHEMA_VERSION,
            "Unsupported schema version",
        )

        parents = event["parents"]

        require(
            isinstance(parents, list)
            and all(isinstance(parent, str) for parent in parents),
            "Invalid event parents",
        )

        output = self._verify_output(event)
        result = (event, output)

        self.verified[digest] = result

        return result


    @staticmethod
    def verify_fetch(event: dict, output: bytes) -> None:
        require(
            not event["parents"],
            "Fetch event must not have parents",
        )
        require(
            len(output) == event["response"]["content_length"],
            "Response body length mismatch",
        )
        require(
            event["request"]["method"] == "GET",
            "Unexpected HTTP method",
        )


    def verify_parse(self, event: dict, output: list[dict]) -> None:
        require(
            len(event["parents"]) == 1,
            "Expected exactly one parse parent",
        )

        fetch_event, html = self.verify_event(event["parents"][0])

        if fetch_event["type"] != "fetch" or not isinstance(html, bytes):
            raise VerificationError("Parse parent must be a fetch event")

        require(
            200 <= fetch_event["response"]["status_code"] < 400,
            "Cannot parse an unsuccessful response",
        )
        require(
            event["input"] == fetch_event["output"],
            "Parse input does not match fetch output",
        )
        require(
            event["parser"]["name"] == PARSER_NAME,
            "Unknown parser",
        )
        require(
            event["parser"]["version"] == PARSER_VERSION,
            "Unsupported parser version",
        )

        expected = parse_page(html, fetch_event["response"]["url"])

        require(
            output == expected,
            "Parser replay produced different records",
        )
        require(
            len(output) == event["record_count"],
            "Parse record count mismatch",
        )


    def verify_aggregate(
        self,
        event: dict,
        output: list[dict],
    ) -> None:
        require(
            event["operation"] == AGGREGATE_OPERATION,
            "Unknown aggregation operation",
        )

        parse_hashes = self._parse_parent_hashes(event)
        pages = self._verified_pages(parse_hashes)

        expected, inputs = aggregate_pages(pages, event["limit"])

        require(
            event["inputs"] == inputs,
            "Aggregation inputs mismatch",
        )
        require(
            output == expected,
            "Aggregation replay produced different records",
        )
        require(
            len(output) == event["record_count"],
            "Aggregate record count mismatch",
        )

        self._verify_stop_reason(event, len(expected), inputs)
        self._verify_merkle(event, output)


    @staticmethod
    def _verify_merkle(event: dict, output: list[dict]) -> None:
        commitment = event["merkle"]

        require(
            commitment["scheme"] == MERKLE_SCHEME,
            "Unsupported Merkle scheme",
        )
        require(
            commitment["size"] == len(output),
            "Merkle tree size mismatch",
        )
        require(
            commitment["root"] == MerkleTree(output).root,
            "Merkle root mismatch",
        )
        

    @staticmethod
    def _verify_stop_reason(
        event: dict,
        count: int,
        inputs: list[dict],
    ) -> None:
        limit = event["limit"]
        empty_page = bool(inputs) and inputs[-1]["take"] == 0

        if event["terminal_fetch"] is not None:
            require(
                count < limit and not empty_page,
                "Unexpected terminal fetch",
            )
            expected = "http_404"
        elif empty_page:
            expected = "empty_page"
        else:
            require(
                count == limit,
                "Aggregation terminated prematurely",
            )
            expected = "limit_reached"

        require(
            event["stop_reason"] == expected,
            "Stop reason mismatch",
        )

        
    def _verified_pages(
        self,
        parse_hashes: list[str],
    ) -> Iterator[ParsedPage]:
        for digest in parse_hashes:
            event, books = self.verify_event(digest)

            if event["type"] != "parse" or not isinstance(books, list):
                raise VerificationError(
                    "Aggregation parent must be a parse event"
                )

            yield ParsedPage(
                event_hash=digest,
                artifact_hash=event["output"],
                books=books,
            )

            
    def _parse_parent_hashes(self, event: dict) -> list[str]:
        parents = event["parents"]
        terminal_fetch = event["terminal_fetch"]

        if terminal_fetch is None:
            return parents

        require(
            bool(parents) and parents[-1] == terminal_fetch,
            "Terminal fetch must be the last parent",
        )

        fetch_event, _ = self.verify_event(terminal_fetch)

        require(
            fetch_event["type"] == "fetch"
            and fetch_event["response"]["status_code"] == 404,
            "Invalid terminal fetch event",
        )

        return parents[:-1]


    def _verify_output(self, event: dict) -> EventOutput:
        event_type = event["type"]

        if event_type == "fetch":
            body = self.store.get(event["output"])
            self.verify_fetch(event, body)
            return body

        require(
            event_type in ("parse", "aggregate"),
            f"Unknown event type: {event_type}",
        )

        records = self.store.get_json(event["output"])

        if not isinstance(records, list) or not all(
            isinstance(record, dict) for record in records
        ):
            raise VerificationError("Expected a list of records")

        if event_type == "parse":
            self.verify_parse(event, records)
        else:
            self.verify_aggregate(event, records)

        return records


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--artifacts", default="artifacts")
    args = parser.parse_args()

    verifier = LineageVerifier(ArtifactStore(args.artifacts))

    try:
        event, output = verifier.verify_event(args.root)

        require(
            event["type"] == "aggregate",
            "Root must be an aggregate event",
        )
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Verification failed: {error}\n")

    print("Verification successful")
    print(f"Root: {args.root}")
    print(f"Verified events: {len(verifier.verified)}")
    print(f"Dataset records: {len(output)}")


if __name__ == "__main__":
    main()