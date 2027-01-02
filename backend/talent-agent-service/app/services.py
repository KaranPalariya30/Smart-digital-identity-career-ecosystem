"""Rules shared by the recruiter routes (and later by the agent)."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Query, Session

from app.config import POLICY_VERSION
from app.database import CandidateProfile, ConsentRecord


def visible_profiles(db: Session) -> Query:
    """The only way recruiter code may read profiles: active consent, current policy."""
    consented = select(ConsentRecord.user_id).where(
        ConsentRecord.withdrawn_at.is_(None),
        ConsentRecord.policy_version == POLICY_VERSION,
    )
    return db.query(CandidateProfile).filter(CandidateProfile.user_id.in_(consented))


def named_in(skill: str, lines: list[str]) -> bool:
    """Whole-word match, so 'java' is not found in 'javascript'."""
    plural = "s?" if len(skill) > 3 else ""   # "REST APIs" names "rest api"
    pattern = rf"(?<![\w+#]){re.escape(skill)}{plural}(?![\w+#])"
    return any(re.search(pattern, line, re.IGNORECASE) for line in lines)
