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
