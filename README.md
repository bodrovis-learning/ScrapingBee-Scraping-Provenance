# Tamper-Evident Data Lineage for Web Scraping in Python

A companion project for the ScrapingBee tutorial [Tamper-Evident Data Lineage for Web Scraping in Python](https://www.scrapingbee.com/blog/web-scraping-data-lineage-provenance/).

This project demonstrates how to build a web scraping pipeline that preserves data provenance, tracks transformations, and detects tampering using cryptographic techniques.

We use [Books to Scrape](https://books.toscrape.com/) as our target website, collecting book titles, URLs, and prices while maintaining a verifiable record of where the data came from and how it was processed.

## Features

- Content-addressed storage using SHA-256 hashes, with automatic artifact deduplication.
- Provenance events documenting HTTP requests, parsing, and data aggregation.
- Merkle DAGs connecting datasets to their original source material.
- Lineage verification with deterministic replay of parsing and aggregation operations.
- Merkle trees and inclusion proofs for verifying individual dataset records.
- An append-only, hash-chained provenance log.
- Ed25519 digital signatures and signed checkpoints.
- External checkpoint anchoring demonstrated using a simulated independent auditor.
- Tampering experiments demonstrating the capabilities and limitations of the verification mechanisms.

No database, blockchain network, or external infrastructure is required.

## Requirements

- Python 3.15 or later.
- [uv](https://docs.astral.sh/uv/) for dependency management and running Python scripts.

The project uses three third-party Python libraries:

- `requests` for making HTTP requests.
- `beautifulsoup4` for parsing HTML.
- `cryptography` for generating and verifying Ed25519 digital signatures.

Everything else is implemented using the Python standard library.

## Installation

Clone the repository:

```bash
git clone https://github.com/bodrovis-learning/ScrapingBee-Scraping-Provenance.git
cd ScrapingBee-Scraping-Provenance
```

Install the dependencies:

```bash
uv sync
```

All commands in this README should be run from the project root.

The scraper uses direct HTTP requests, so no API key or additional configuration is required.

## Usage

### Collecting data

Run the scraper and specify the desired number of books:

```bash
uv run src/scraping_provenance/scraper.py 25
```

To save the resulting dataset to a JSON file:

```bash
uv run src/scraping_provenance/scraper.py 25 > books.json
```

The scraper automatically:

- Downloads and preserves HTML pages.
- Extracts book records.
- Records fetching, parsing, and aggregation events.
- Builds a Merkle tree for the resulting dataset.
- Appends the completed scraping run to the provenance log.

The dataset is written to standard output, while diagnostic information, including provenance hashes, is written to standard error.

Keep the aggregate event hash printed by the scraper, as it identifies the root of the data lineage graph for that particular scraping run.

### Inspecting provenance events

Retrieve a stored provenance event using its SHA-256 hash:

```bash
uv run src/scraping_provenance/inspect_event.py EVENT_HASH
```

Replace `EVENT_HASH` with an actual event hash.

For example, inspecting an aggregate event allows you to discover its parent events, input artifacts, dataset hash, and Merkle tree commitment.

### Verifying data lineage

Verify an entire scraping run using its aggregate event hash:

```bash
uv run src/scraping_provenance/verify.py AGGREGATE_HASH
```

The verifier checks artifact integrity, validates relationships between provenance events, replays recorded transformations, and verifies the dataset's Merkle commitment.

No additional HTTP requests are made during verification.

### Generating and verifying Merkle inclusion proofs

Generate an inclusion proof for an individual book record:

```bash
uv run src/scraping_provenance/proof.py create AGGREGATE_HASH 0 > proof.json
```

Record indices are zero-based, so `0` identifies the first book in the dataset.

Next, retrieve the Merkle root and tree size from the corresponding aggregate event using `inspect_event.py`.

Verify the inclusion proof:

```bash
uv run src/scraping_provenance/proof.py verify proof.json --root MERKLE_ROOT --size 25
```

Replace `MERKLE_ROOT` with the expected root and `25` with the actual dataset size.

Proof verification does not require access to the original dataset or artifact storage, but it does require a trusted Merkle root and tree size.

### Verifying the provenance log

Check the internal consistency of the provenance log:

```bash
uv run src/scraping_provenance/provenance_log.py
```

Alternatively, verify the log against a previously preserved head hash:

```bash
uv run src/scraping_provenance/provenance_log.py --head EXPECTED_HEAD
```

The latter checks whether the log matches a particular committed state.

### Creating signed checkpoints

Generate an Ed25519 key pair:

```bash
uv run src/scraping_provenance/checkpoint.py keygen
```

This creates two files:

- `private.key`: the private signing key. Keep it secret.
- `public.key`: the public verification key.

Sign the current state of the provenance log:

```bash
uv run src/scraping_provenance/checkpoint.py sign checkpoint.json
```

Verify the signed checkpoint:

```bash
uv run src/scraping_provenance/checkpoint.py verify checkpoint.json
```

To simulate external anchoring, copy the checkpoint and public key to a separate directory:

```bash
mkdir auditor
cp checkpoint.json public.key auditor/
```

Verify the log against the preserved checkpoint:

```bash
uv run src/scraping_provenance/checkpoint.py verify auditor/checkpoint.json --public-key auditor/public.key
```

Previously created checkpoints remain valid as the log grows, provided the committed history has not changed.

In a production environment, checkpoints should be preserved in an independently controlled location. A separate local directory is used here for demonstration purposes only.

### Experimenting with tampering

The project includes a `tamper.py` script that modifies an existing provenance log entry and recalculates the entire hash chain.

**Warning:** this script deliberately modifies your provenance log. Back it up before proceeding.

```bash
cp provenance.jsonl provenance.backup.jsonl

uv run src/scraping_provenance/tamper.py
```

The rewritten log remains internally consistent and passes ordinary log verification:

```bash
uv run src/scraping_provenance/provenance_log.py
```

However, verification against a previously preserved checkpoint covering the modified entry detects the rewritten history:

```bash
uv run src/scraping_provenance/checkpoint.py verify auditor/checkpoint.json --public-key auditor/public.key
```

Restore the original log afterward:

```bash
cp provenance.backup.jsonl provenance.jsonl
```

The accompanying tutorial covers additional tampering experiments involving stored HTML, Merkle inclusion proofs, digital signatures, and log truncation.

## Project structure

```text
src/scraping_provenance/
├── __init__.py
├── aggregation.py
├── book_parser.py
├── checkpoint.py
├── inspect_event.py
├── merkle.py
├── proof.py
├── provenance.py
├── provenance_log.py
├── scraper.py
├── storage.py
├── tamper.py
└── verify.py
```

| Module | Responsibility |
|---|---|
| `scraper.py` | HTTP requests, pagination, and scraping pipeline orchestration |
| `book_parser.py` | Extracting book records from HTML |
| `storage.py` | Content-addressed storage and deterministic JSON serialization |
| `provenance.py` | Recording provenance events and connecting lineage graphs |
| `aggregation.py` | Deterministic dataset aggregation |
| `verify.py` | Lineage verification and transformation replay |
| `merkle.py` | Merkle tree construction and inclusion proof verification |
| `proof.py` | Command-line interface for generating and verifying inclusion proofs |
| `provenance_log.py` | Append-only, hash-chained scraping history |
| `checkpoint.py` | Ed25519 key management, checkpoint signing, and verification |
| `inspect_event.py` | Inspecting stored provenance events |
| `tamper.py` | Demonstrating historical log manipulation |

## Generated files

Running the project produces several files and directories:

| Path | Description |
|---|---|
| `artifacts/sha256/` | Content-addressed HTML, JSON datasets, and provenance events |
| `provenance.jsonl` | Hash-chained provenance log |
| `private.key` | Private Ed25519 signing key |
| `public.key` | Public Ed25519 verification key |
| `checkpoint.json` | Signed provenance checkpoint |
| `proof.json` | Merkle inclusion proof |
| `auditor/` | Simulated independent checkpoint storage |

These files are generated locally and are not required to install the project.

Never commit private signing keys to version control.

## Limitations

This is an educational project rather than a production-ready data provenance platform.

In particular:

- Cryptographic integrity does not establish the accuracy or authenticity of the original scraped data.
- Transformation replay demonstrates reproducibility, not the absence of bugs.
- The provenance log assumes a single writer.
- Application-generated timestamps are not independently authenticated.
- Historical modifications can only be reliably detected against trusted cryptographic commitments.
- Cryptographic commitments cannot recover deleted artifacts.
- Local files are tamper-evident, not physically immutable.

The accompanying tutorial discusses these limitations and possible improvements for production environments.

## Using ScrapingBee

Although the example scraper uses direct HTTP requests, the provenance architecture is independent of the fetching mechanism.

You can adapt the fetching layer to use the [ScrapingBee API](https://www.scrapingbee.com/), browser automation, or another data retrieval service, provided the resulting content and metadata are normalized for the pipeline.

The underlying artifact storage, lineage tracking, Merkle trees, and verification mechanisms can remain unchanged.

## Further reading

- [Tamper-Evident Data Lineage for Web Scraping in Python](https://www.scrapingbee.com/blog/web-scraping-data-lineage-provenance/) — the accompanying tutorial explaining the architecture, implementation, and practical experiments.
- [RFC 9162 — Certificate Transparency Version 2.0](https://www.rfc-editor.org/rfc/rfc9162.html) — the Merkle tree construction approach used by this project.
- [RFC 8032 — Edwards-Curve Digital Signature Algorithm (EdDSA)](https://www.rfc-editor.org/rfc/rfc8032.html) — the specification covering Ed25519.
- [RFC 8785 — JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785.html) — further reading on deterministic JSON serialization. This project uses a simplified serialization approach rather than a full implementation of this standard.
- [RFC 3161 — Time-Stamp Protocol](https://www.rfc-editor.org/rfc/rfc3161.html) — a potential approach to independent timestamping and external anchoring.

## License

This project is released under the [MIT License](LICENSE).

Copyright (c) 2026 bodrovis.