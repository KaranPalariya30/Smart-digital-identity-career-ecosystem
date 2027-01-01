from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Integer, String, create_engine, event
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


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    with SessionLocal() as db:
        yield db
