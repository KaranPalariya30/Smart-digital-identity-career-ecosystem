"""A student's own consent and profile. The user id always comes from the login."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import audit
from app.auth import User, require_role
from app.config import POLICY_VERSION, SHARED_FIELDS
from app.database import AgentSearch, CandidateProfile, ConsentRecord, ShortlistEntry, get_db, now
from app.schemas import Visibility, VisibilityUpdate

router = APIRouter(prefix="/api/talent/visibility", tags=["visibility"])
student = require_role("STUDENT")


def _active_consents(db: Session, user_id: int) -> list[ConsentRecord]:
    return (db.query(ConsentRecord)
            .filter(ConsentRecord.user_id == user_id, ConsentRecord.withdrawn_at.is_(None))
            .all())


def _state(db: Session, user_id: int) -> Visibility:
    profile = db.get(CandidateProfile, user_id)
    history = (db.query(ConsentRecord).filter(ConsentRecord.user_id == user_id)
               .order_by(ConsentRecord.id.desc()).all())
    return Visibility(
        visible=profile is not None and any(c.withdrawn_at is None for c in history),
        policy_version=POLICY_VERSION,
        shared_with_recruiters=SHARED_FIELDS,
        profile=profile,
        consent_history=history,
    )


@router.get("", response_model=Visibility)
def get_visibility(user: User = Depends(student), db: Session = Depends(get_db)):
    return _state(db, user.id)


@router.put("", response_model=Visibility, summary="Give consent and save the reviewed profile")
def put_visibility(body: VisibilityUpdate, user: User = Depends(student), db: Session = Depends(get_db)):
    active = _active_consents(db, user.id)
    # Consent given under an older policy is closed and recorded again.
    if not any(c.policy_version == POLICY_VERSION for c in active):
        for old in active:
            old.withdrawn_at = now()
        db.add(ConsentRecord(user_id=user.id, policy_version=POLICY_VERSION))
        audit.record(db, "consent.granted", actor=user, candidate_id=user.id, detail=POLICY_VERSION)

    profile = db.get(CandidateProfile, user.id)
    if profile is None:
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)
    for field, value in body.model_dump(exclude={"consent"}).items():
        setattr(profile, field, list(dict.fromkeys(value)) if field == "skills" else value)
    profile.name = user.name
    audit.record(db, "profile.saved", actor=user, candidate_id=user.id)
    db.commit()
    return _state(db, user.id)


@router.delete("", response_model=Visibility, summary="Withdraw consent and delete the profile")
def delete_visibility(user: User = Depends(student), db: Session = Depends(get_db)):
    active = _active_consents(db, user.id)
    profile = db.get(CandidateProfile, user.id)
    for consent in active:
        consent.withdrawn_at = now()
    if profile is not None:
        db.delete(profile)
    # Recruiters' saved entries and notes about this student go too.
    db.query(ShortlistEntry).filter(ShortlistEntry.candidate_id == user.id).delete()
    for search in db.query(AgentSearch):
        kept = [r for r in search.results if r["candidate_id"] != user.id]
        if len(kept) != len(search.results):
            search.results = kept
    if active or profile is not None:
        audit.record(db, "consent.withdrawn", actor=user, candidate_id=user.id)
    db.commit()
    return _state(db, user.id)
