-- Saved agent searches (PostgreSQL). SQLite creates them automatically.
CREATE TABLE IF NOT EXISTS agent_searches (
    id            SERIAL PRIMARY KEY,
    recruiter_id  INTEGER NOT NULL,
    criteria      JSON NOT NULL,
    results       JSON NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_agent_searches_recruiter_id ON agent_searches (recruiter_id);
