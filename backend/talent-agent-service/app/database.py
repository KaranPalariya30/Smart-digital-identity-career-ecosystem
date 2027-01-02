from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Integer, String, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_URL

_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if _sqlite else {})

if _sqlite:
    @event.listens_for(engine, "connect")
    def _secure_delete(connection, _):
        # Overwrite deleted rows, so withdrawn resume data does not linger in the file.
        connection.execute("PRAGMA secure_delete = ON")

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class CandidateProfile(Base):
    """Exists only while the student's consent is active."""
    __tablename__ = "candidate_profiles"

    user_id = Column(Integer, primary_key=True, autoincrement=False)
    name = Column(String(255), nullable=False)
    graduation_year = Column(Integer, nullable=False)
    availability = Column(String(20), nullable=False)
    skills = Column(JSON, nullable=False)        # self-reported, never "verified"
    projects = Column(JSON, nullable=False)
    experience = Column(JSON, nullable=False)
    education = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now, onupdate=now)


class ConsentRecord(Base):
    """One row per consent period. Rows are never deleted."""
    __tablename__ = "consent_records"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    policy_version = Column(String(20), nullable=False)
    granted_at = Column(DateTime(timezone=True), nullable=False, default=now)
    withdrawn_at = Column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    at = Column(DateTime(timezone=True), nullable=False, default=now)
    actor_id = Column(Integer, index=True)       # None when the caller is unknown
    actor_role = Column(String(20))
    action = Column(String(50), nullable=False)
    candidate_id = Column(Integer, index=True)
    outcome = Column(String(10), nullable=False)  # allowed | denied
    detail = Column(String(255))


class RecruiterProfile(Base):
    __tablename__ = "recruiter_profiles"

    user_id = Column(Integer, primary_key=True, autoincrement=False)
    organization = Column(String(200), nullable=False)
    title = Column(String(100))
    website = Column(String(200))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=now, onupdate=now)


class ShortlistEntry(Base):
    __tablename__ = "shortlist_entries"
    __table_args__ = (UniqueConstraint("recruiter_id", "candidate_id"),)

    id = Column(Integer, primary_key=True)
    recruiter_id = Column(Integer, nullable=False, index=True)
    candidate_id = Column(Integer, nullable=False, index=True)
    note = Column(String(500), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


class AgentSearch(Base):
    """A ranking a recruiter ran, kept for follow-up questions. Holds no names."""
    __tablename__ = "agent_searches"

    id = Column(Integer, primary_key=True)
    recruiter_id = Column(Integer, nullable=False, index=True)
    criteria = Column(JSON, nullable=False)
    results = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    with SessionLocal() as db:
        yield db
