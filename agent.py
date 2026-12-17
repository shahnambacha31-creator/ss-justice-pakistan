"""SS JUSTICE safe research scheduler entrypoint (no network fetching by default)."""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

DDL = """
CREATE TABLE IF NOT EXISTS research_runs (
 id BIGSERIAL PRIMARY KEY,
 started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 completed_at TIMESTAMPTZ,
 status TEXT NOT NULL,
 sources_considered INTEGER NOT NULL DEFAULT 0,
 documents_ingested INTEGER NOT NULL DEFAULT 0,
 note TEXT
);
CREATE TABLE IF NOT EXISTS legal_sources (
 id BIGSERIAL PRIMARY KEY,
 jurisdiction TEXT NOT NULL,
 title TEXT NOT NULL,
 official_url TEXT NOT NULL UNIQUE,
 permission_status TEXT NOT NULL DEFAULT 'pending_review',
 last_checked_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS legal_documents (
 id BIGSERIAL PRIMARY KEY,
 source_id BIGINT REFERENCES legal_sources(id),
 title TEXT NOT NULL,
 canonical_url TEXT NOT NULL UNIQUE,
 document_type TEXT NOT NULL,
 jurisdiction TEXT NOT NULL,
 effective_date DATE,
 content_sha256 TEXT,
 source_verified BOOLEAN NOT NULL DEFAULT FALSE,
 ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

def main():
    sources = json.loads(Path(__file__).with_name("sources.json").read_text())["sources"]
    enabled = os.getenv("ENABLE_FETCH", "false").lower() == "true"
    if enabled:
        raise RuntimeError("Fetching intentionally blocked until source-specific permissions and verification workflow are implemented.")
    note = "Safe dry run: fetching disabled; no legal documents downloaded"
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg
        with psycopg.connect(url) as conn:
            with conn.cursor() as cur:
                cur.execute(DDL)
                cur.execute("INSERT INTO research_runs(status, sources_considered, note, completed_at) VALUES (%s,%s,%s,%s)", ("dry_run", len(sources), note, datetime.now(timezone.utc)))
        logging.info("Database schema and audit run recorded")
    else:
        logging.warning("DATABASE_URL missing; database not changed")
    logging.info(note)

if __name__ == "__main__":
    main()
