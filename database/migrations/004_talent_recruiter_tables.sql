-- Recruiter tables (PostgreSQL). SQLite creates them automatically.
CREATE TABLE IF NOT EXISTS recruiter_profiles (
    user_id       INTEGER PRIMARY KEY,
    organization  VARCHAR(200) NOT NULL,
    title         VARCHAR(100),
    website       VARCHAR(200),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS shortlist_entries (
    id            SERIAL PRIMARY KEY,
    recruiter_id  INTEGER NOT NULL,
    candidate_id  INTEGER NOT NULL,
    note          VARCHAR(500) NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (recruiter_id, candidate_id)
);
CREATE INDEX IF NOT EXISTS ix_shortlist_entries_recruiter_id ON shortlist_entries (recruiter_id);
CREATE INDEX IF NOT EXISTS ix_shortlist_entries_candidate_id ON shortlist_entries (candidate_id);
