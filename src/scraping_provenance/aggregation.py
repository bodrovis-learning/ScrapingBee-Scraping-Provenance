from collections.abc import Iterable
from dataclasses import dataclass

AGGREGATE_OPERATION = "concat_and_limit"


@dataclass(frozen=True)
class ParsedPage:
    event_hash: str
    artifact_hash: str
    books: list[dict]


def aggregate_pages(
    pages: Iterable[ParsedPage],
    limit: int,
) -> tuple[list[dict], list[dict]]:
    if type(limit) is not int or limit < 1:
        raise ValueError("Limit must be a positive integer")

    books = []
    inputs = []
    empty_page = False

    for page in pages:
        if len(books) >= limit or empty_page:
            raise ValueError("Unexpected page after termination")

        selected = page.books[:limit - len(books)]
        books.extend(selected)

        inputs.append({
            "event": page.event_hash,
            "artifact": page.artifact_hash,
            "take": len(selected),
        })

        empty_page = not page.books

    return books, inputs