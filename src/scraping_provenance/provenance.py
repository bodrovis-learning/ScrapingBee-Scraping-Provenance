from collections.abc import Iterator
from datetime import datetime, timezone

import requests

from aggregation import (
    AGGREGATE_OPERATION,
    ParsedPage,
    aggregate_pages,
)
from merkle import MERKLE_SCHEME, MerkleTree
from storage import ArtifactStore

SCHEMA_VERSION = 1
PARSER_NAME = "books_to_scrape"
PARSER_VERSION = "1.0.0"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _record_event(
    store: ArtifactStore,
    *,
    event_type: str,
    parents: list[str],
    output: str,
    **details: object,
) -> str:
    event = {
        **details,
        "schema_version": SCHEMA_VERSION,
        "type": event_type,
        "timestamp": utc_now(),
        "parents": parents,
        "output": output,
    }

    return store.put_json(event)


def record_fetch(
    store: ArtifactStore,
    response: requests.Response,
) -> str:
    artifact_hash = store.put(response.content)

    return _record_event(
        store,
        event_type="fetch",
        parents=[],
        output=artifact_hash,
        request={
            "method": response.request.method,
            "url": response.request.url,
        },
        response={
            "url": response.url,
            "status_code": response.status_code,
            "content_type": response.headers.get("Content-Type"),
            "content_length": len(response.content),
        },
    )


def record_parse(
    store: ArtifactStore,
    fetch_hash: str,
    html_hash: str,
    books: list[dict],
) -> str:
    output_hash = store.put_json(books)

    return _record_event(
        store,
        event_type="parse",
        parents=[fetch_hash],
        output=output_hash,
        input=html_hash,
        parser={
            "name": PARSER_NAME,
            "version": PARSER_VERSION,
        },
        record_count=len(books),
    )


def record_aggregate(
    store: ArtifactStore,
    parse_hashes: list[str],
    limit: int,
    stop_reason: str,
    terminal_fetch: str | None = None,
) -> str:
    pages = _load_parsed_pages(store, parse_hashes)
    books, inputs = aggregate_pages(pages, limit)

    output_hash = store.put_json(books)
    tree = MerkleTree(books)

    parents = list(parse_hashes)

    if terminal_fetch is not None:
        parents.append(terminal_fetch)

    return _record_event(
        store,
        event_type="aggregate",
        parents=parents,
        output=output_hash,
        inputs=inputs,
        operation=AGGREGATE_OPERATION,
        limit=limit,
        record_count=len(books),
        stop_reason=stop_reason,
        terminal_fetch=terminal_fetch,
        merkle={
            "scheme": MERKLE_SCHEME,
            "root": tree.root,
            "size": len(books),
        },
    )


def _load_parsed_pages(
    store: ArtifactStore,
    parse_hashes: list[str],
) -> Iterator[ParsedPage]:
    for parse_hash in parse_hashes:
        event = store.get_json(parse_hash)

        if event["type"] != "parse":
            raise ValueError("Expected a parse event")

        artifact_hash = event["output"]
        books = store.get_json(artifact_hash)

        if not isinstance(books, list):
            raise ValueError("Expected a list of books")

        yield ParsedPage(
            event_hash=parse_hash,
            artifact_hash=artifact_hash,
            books=books,
        )