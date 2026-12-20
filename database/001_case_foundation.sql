-- SS JUSTICE Pakistan MVP foundation, additive schema only.
-- Run manually against a dedicated development PostgreSQL database after review.
-- No automatic ingestion, external access, or deployment is enabled.
BEGIN;
CREATE TABLE IF NOT EXISTS app_users (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 external_auth_subject TEXT NOT NULL UNIQUE,
 display_name TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cases (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 owner_user_id BIGINT NOT NULL REFERENCES app_users(id),
 jurisdiction TEXT NOT NULL DEFAULT 'PK',
 title TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','submitted','under_review','archived')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS case_parties (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 case_id BIGINT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 party_role TEXT NOT NULL CHECK (party_role IN ('applicant','respondent')),
 display_label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_evidence (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 case_id BIGINT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 uploaded_by_user_id BIGINT NOT NULL REFERENCES app_users(id),
 filename TEXT NOT NULL,
 object_storage_key TEXT NOT NULL UNIQUE,
 sha256 TEXT,
 verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('unverified','reviewed','rejected')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS case_assessments (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 case_id BIGINT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 assessment_text TEXT NOT NULL,
 model_identifier TEXT NOT NULL,
 disclaimer TEXT NOT NULL DEFAULT 'Preliminary legal information only; not a court judgment or legal advice.',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS assessment_citations (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 assessment_id BIGINT NOT NULL REFERENCES case_assessments(id) ON DELETE CASCADE,
 source_title TEXT NOT NULL,
 official_url TEXT NOT NULL,
 pinpoint TEXT,
 verified BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_cases_owner ON cases(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_case_parties_case ON case_parties(case_id);
CREATE INDEX IF NOT EXISTS idx_case_evidence_case ON case_evidence(case_id);
CREATE INDEX IF NOT EXISTS idx_case_assessments_case ON case_assessments(case_id);
COMMIT;
-- IMPORTANT: Application-level authorization and row-level security must be designed
-- and tested before exposing these tables through any public API.
