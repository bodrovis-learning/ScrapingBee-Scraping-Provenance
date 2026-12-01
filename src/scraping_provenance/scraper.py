import argparse
import json
import sys
from dataclasses import dataclass
from itertools import count
from urllib.parse import urljoin

import requests

from book_parser import parse_page
from provenance import record_aggregate, record_fetch, record_parse
from provenance_log import ProvenanceLog
from storage import ArtifactStore

BASE_URL = "https://books.toscrape.com/catalogue/"


@dataclass
class CollectionResult:
    parse_hashes: list[str]
    stop_reason: str
    terminal_fetch: str | None = None


def fetch_page(
    session: requests.Session,
    page: int,
) -> requests.Response:
    url = urljoin(BASE_URL, f"page-{page}.html")
    response = session.get(url, timeout=30)

    if response.status_code != 404:
        response.raise_for_status()

    return response


def parse_and_record_page(
    store: ArtifactStore,
    fetch_hash: str,
) -> tuple[str, int]:
    event = store.get_json(fetch_hash)
    html_hash = event["output"]

    books = parse_page(
        store.get(html_hash),
        event["response"]["url"],
    )

    parse_hash = record_parse(
        store,
        fetch_hash,
        html_hash,
        books,
    )

    return parse_hash, len(books)


def collect_pages(
    session: requests.Session,
    store: ArtifactStore,
    limit: int,
) -> CollectionResult:
    parse_hashes = []
    collected = 0

    for page in count(1):
        response = fetch_page(session, page)
        fetch_hash = record_fetch(store, response)

        print(f"Page {page}: fetch={fetch_hash}", file=sys.stderr)

        if response.status_code == 404:
            return CollectionResult(
                parse_hashes,
                "http_404",
                fetch_hash,
            )

        parse_hash, record_count = parse_and_record_page(
            store,
            fetch_hash,
        )

        parse_hashes.append(parse_hash)

        print(f"Page {page}: parse={parse_hash}", file=sys.stderr)

        if record_count == 0:
            return CollectionResult(parse_hashes, "empty_page")

        collected += record_count

        if collected >= limit:
            return CollectionResult(parse_hashes, "limit_reached")


def finalize_run(
    store: ArtifactStore,
    result: CollectionResult,
    limit: int,
) -> list[dict]:
    aggregate_hash = record_aggregate(
        store,
        result.parse_hashes,
        limit,
        result.stop_reason,
        result.terminal_fetch,
    )

    print(f"Aggregate: {aggregate_hash}", file=sys.stderr)

    event = store.get_json(aggregate_hash)
    dataset = store.get_json(event["output"])

    entry = ProvenanceLog().append(aggregate_hash)

    print(
        f"Log entry #{entry['sequence']}: {entry['hash']}",
        file=sys.stderr,
    )

    return dataset


def scrape_books(limit: int) -> list[dict]:
    if limit < 1:
        raise ValueError("Limit must be a positive integer")

    store = ArtifactStore()

    with requests.Session() as session:
        result = collect_pages(session, store, limit)

    return finalize_run(store, result, limit)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("limit", type=int)
    args = parser.parse_args()

    books = scrape_books(args.limit)

    print(json.dumps(books, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()