"""Recruiter routes. Every read of candidate data is consent-checked and audited."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import audit
from app.auth import User, require_role
from app.clients.blockchain import read_credentials
from app.database import AuditLog, CandidateProfile, RecruiterProfile, ShortlistEntry, get_db
from app.schemas import (Activity, CandidateDetail, CandidateList, CandidateSummary,
                         Organization, ShortlistItem, ShortlistNote)
from app.services import named_in, visible_profiles

router = APIRouter(prefix="/api/talent/recruiter", tags=["recruiter"])
recruiter = require_role("RECRUITER")


def _shortlisted(db: Session, recruiter_id: int) -> set[int]:
    rows = db.query(ShortlistEntry.candidate_id).filter(ShortlistEntry.recruiter_id == recruiter_id)
    return {r.candidate_id for r in rows}


def _candidate(db: Session, user: User, candidate_id: int, action: str) -> CandidateProfile:
    profile = visible_profiles(db).filter(CandidateProfile.user_id == candidate_id).first()
    if profile is None:
        # Same answer for "does not exist" and "has not consented".
        audit.record(db, action, actor=user, candidate_id=candidate_id, outcome="denied")
        db.commit()
        raise HTTPException(404, "Candidate not found")
    return profile


@router.get("/organization", response_model=Organization | None)
def get_organization(user: User = Depends(recruiter), db: Session = Depends(get_db)):
    return db.get(RecruiterProfile, user.id)


@router.put("/organization", response_model=Organization)
def put_organization(body: Organization, user: User = Depends(recruiter), db: Session = Depends(get_db)):
    row = db.get(RecruiterProfile, user.id)
    if row is None:
        row = RecruiterProfile(user_id=user.id)
        db.add(row)
    for field, value in body.model_dump().items():
        setattr(row, field, value)
    audit.record(db, "organization.saved", actor=user)
    db.commit()
    return row


@router.get("/candidates", response_model=CandidateList)
def search_candidates(
    skills: str = Query("", max_length=300, description="Comma-separated; all must be listed"),
    keyword: str = Query("", max_length=100, description="Text in projects or experience"),
    graduation_year: int | None = None,
    availability: Literal["internship", "full_time", "both", "not_looking"] | None = None,
    has_projects: bool = False,
    has_experience: bool = False,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: User = Depends(recruiter),
    db: Session = Depends(get_db),
):
    query = visible_profiles(db)
    if graduation_year is not None:
        query = query.filter(CandidateProfile.graduation_year == graduation_year)
    if availability in ("internship", "full_time"):
        query = query.filter(CandidateProfile.availability.in_([availability, "both"]))
    elif availability:
        query = query.filter(CandidateProfile.availability == availability)
    else:
        query = query.filter(CandidateProfile.availability != "not_looking")

    wanted = {s.strip().lower() for s in skills.split(",") if s.strip()}
    text = keyword.strip().lower()
    # Filtering the JSON columns in Python is fine for hundreds of candidates.
    matches = [
        p for p in query.order_by(CandidateProfile.updated_at.desc(), CandidateProfile.user_id)
        if wanted <= set(p.skills)
        and (not text or any(text in line.lower() for line in p.projects + p.experience))
        and (not has_projects or p.projects)
        and (not has_experience or p.experience)
    ]
    page = matches[offset:offset + limit]
    saved = _shortlisted(db, user.id)

    audit.record(db, "candidates.searched", actor=user,
                 detail=f"skills={sorted(wanted)} keyword={text!r} year={graduation_year} "
                        f"availability={availability} results={len(matches)}")
    for profile in page:
        audit.record(db, "candidate.listed", actor=user, candidate_id=profile.user_id)
    db.commit()

    return CandidateList(total=len(matches), candidates=[
        CandidateSummary(
            candidate_id=p.user_id, name=p.name, graduation_year=p.graduation_year,
            availability=p.availability, self_reported_skills=p.skills,
            project_lines=len(p.projects), experience_lines=len(p.experience),
            shortlisted=p.user_id in saved,
        ) for p in page
    ])


@router.get("/candidates/{candidate_id}", response_model=CandidateDetail)
def view_candidate(candidate_id: int, user: User = Depends(recruiter), db: Session = Depends(get_db)):
    p = _candidate(db, user, candidate_id, "candidate.viewed")
    audit.record(db, "candidate.viewed", actor=user, candidate_id=candidate_id)
    db.commit()

    report = read_credentials(candidate_id, user.id)
    credentials = report.credentials if report else []
    verified = {s.lower() for s in report.verified_skills} if report else set()
    others = [s for s in p.skills if s not in verified]
    mentioned = [s for s in others if named_in(s, p.projects + p.experience)]

    return CandidateDetail(
        candidate_id=p.user_id, name=p.name, graduation_year=p.graduation_year,
        availability=p.availability, projects=p.projects, experience=p.experience,
        education=p.education, shortlisted=candidate_id in _shortlisted(db, user.id),
        verified_skills=sorted(verified), mentioned_in_work=mentioned,
        self_reported_only=[s for s in others if s not in mentioned],
        credential_check="ok" if report else "unavailable", credentials=credentials,
    )


@router.get("/shortlist", response_model=list[ShortlistItem])
def get_shortlist(user: User = Depends(recruiter), db: Session = Depends(get_db)):
    profiles = {p.user_id: p for p in visible_profiles(db)}
    entries = (db.query(ShortlistEntry).filter(ShortlistEntry.recruiter_id == user.id)
               .order_by(ShortlistEntry.id.desc()).all())
    items = [
        ShortlistItem(candidate_id=e.candidate_id, name=profiles[e.candidate_id].name,
                      note=e.note, created_at=e.created_at)
        for e in entries if e.candidate_id in profiles
    ]
    for item in items:
        audit.record(db, "candidate.listed", actor=user, candidate_id=item.candidate_id,
                     detail="shortlist")
    db.commit()
    return items


@router.put("/shortlist/{candidate_id}", status_code=204)
def add_to_shortlist(candidate_id: int, body: ShortlistNote,
                     user: User = Depends(recruiter), db: Session = Depends(get_db)):
    _candidate(db, user, candidate_id, "shortlist.saved")
    entry = (db.query(ShortlistEntry)
             .filter_by(recruiter_id=user.id, candidate_id=candidate_id).first())
    if entry is None:
        entry = ShortlistEntry(recruiter_id=user.id, candidate_id=candidate_id)
        db.add(entry)
    entry.note = body.note
    audit.record(db, "shortlist.saved", actor=user, candidate_id=candidate_id)
    db.commit()


@router.delete("/shortlist/{candidate_id}", status_code=204)
def remove_from_shortlist(candidate_id: int, user: User = Depends(recruiter), db: Session = Depends(get_db)):
    removed = (db.query(ShortlistEntry)
               .filter_by(recruiter_id=user.id, candidate_id=candidate_id).delete())
    if removed:
        audit.record(db, "shortlist.removed", actor=user, candidate_id=candidate_id)
    db.commit()


@router.get("/activity", response_model=list[Activity])
def my_activity(limit: int = Query(50, ge=1, le=200),
                user: User = Depends(recruiter), db: Session = Depends(get_db)):
    return (db.query(AuditLog).filter(AuditLog.actor_id == user.id)
            .order_by(AuditLog.id.desc()).limit(limit).all())
