-- Talent service tables (PostgreSQL). SQLite creates them automatically.
CREATE TABLE IF NOT EXISTS candidate_profiles (
    user_id          INTEGER PRIMARY KEY,
    name             VARCHAR(255) NOT NULL,
    graduation_year  INTEGER NOT NULL,
    availability     VARCHAR(20) NOT NULL,
    skills           JSON NOT NULL,
    projects         JSON NOT NULL,
    experience       JSON NOT NULL,
    education        JSON NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS consent_records (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL,
    policy_version  VARCHAR(20) NOT NULL,
    granted_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    withdrawn_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_consent_records_user_id ON consent_records (user_id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id            SERIAL PRIMARY KEY,
    at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id      INTEGER,
    actor_role    VARCHAR(20),
    action        VARCHAR(50) NOT NULL,
    candidate_id  INTEGER,
    outcome       VARCHAR(10) NOT NULL,
    detail        VARCHAR(255)
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_actor_id ON audit_logs (actor_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_candidate_id ON audit_logs (candidate_id);
