# SS JUSTICE — Pakistan Legal Research Agent

Initial safe research-agent scaffold. This is not a legal advice service or a deployed agent.

## Behavior
- Reads only explicit allowlisted official source URLs from `sources.json`.
- Fetching is disabled by default (`ENABLE_FETCH=false`).
- No automatic bulk downloads, no authenticity verdicts, and no uncited legal conclusions.
- Writes structured ingestion audit records to PostgreSQL when `DATABASE_URL` is configured.

## Run
`pip install -r requirements.txt`
`python agent.py`

Before enabling fetching, review each source's permissions, robots policies, licensing and document provenance. Keep DATABASE_URL as a Render secret; never commit credentials.

## Working demo: Constitution search

Search the English Constitution of Pakistan, Ministry of Law and Justice 14th edition (21 November 2025, through the Twenty-Seventh Amendment). The index has 329 article records, including entries the publisher lists as omitted. Each hit opens the relevant physical page of the [official PDF](https://www.pakp.gov.pk/wp-content/uploads/2024/07/CoP27thA.pdf).

### Use the prebuilt index

In GitHub Actions, open the latest successful **SS JUSTICE Constitution search check** and download the private `ss-justice-constitution-search-index` artifact. Unzip it alongside `constitution_search.py`. With Python 3.10+ and SQLite FTS5, run:

```sh
python3 constitution_search.py serve constitution.sqlite3
```

On the same computer, open http://127.0.0.1:8765 and try `Article 10A`, `right to education`, or `freedom of speech`. For a terminal search:

```sh
python3 constitution_search.py search constitution.sqlite3 'Article 10A'
```

### Rebuild from the source

Install Poppler (`pdftotext`), save the official PDF above as `constitution.pdf`, and run:

```sh
python3 constitution_search.py build constitution.pdf constitution.sqlite3
python3 constitution_search.py check constitution.sqlite3
```

Builds reject changed PDF bytes rather than silently reusing an article layout on a different edition. Search returns short machine-extracted excerpts and page links, not legal advice or a determination of current law. Footnotes, schedules, and the annex are not separately indexed. The demo is a local, read-only SQLite application, not a production PostgreSQL import or deployment.

### Static frontend data

The same successful Actions run provides `ss-justice-constitution-2025-json`, a private ZIP containing the compact `ss-justice-constitution-2025.json` file. To reproduce it locally, rebuild the index with the latest script and run:

```sh
python3 constitution_search.py export constitution.sqlite3 > ss-justice-constitution-2025.json.tmp &&
  mv ss-justice-constitution-2025.json.tmp ss-justice-constitution-2025.json
```

Schema version 1 has document- and edition-level metadata plus an `articles` array. Every article has `id`, `title`, `text`, `pdf_page_start`, `pdf_page_end`, `citation_url` and `status`. Page numbers are 1-based physical PDF pages; Article `270C` has no operative text in this edition and points to its omitted entry in the contents. This file is a dated, machine-extracted research reference, not a declaration of current law.
