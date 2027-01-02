"""Run a search: consent, eligibility, credential check, score, rank, save."""
from sqlalchemy.orm import Session

from app import audit
from app.agent.scoring import is_eligible, score
from app.auth import User
from app.clients.blockchain import read_credentials
from app.config import MAX_EVALUATED, SCORE_WEIGHTS
from app.database import AgentSearch, CandidateProfile, ShortlistEntry
from app.schemas import SearchCriteria
from app.services import visible_profiles

GIVE_UP_AFTER = 3  # consecutive credential failures, so an outage does not stall the search


def run_search(db: Session, user: User, criteria: SearchCriteria) -> dict:
    profiles = visible_profiles(db).order_by(CandidateProfile.updated_at.desc(), CandidateProfile.user_id)
    eligible = [p for p in profiles if is_eligible(p, criteria)]

    warnings, results, failures = [], [], 0
    if len(eligible) > MAX_EVALUATED:
        warnings.append(f"Only the {MAX_EVALUATED} most recently updated eligible profiles were scored.")
    for profile in eligible[:MAX_EVALUATED]:
        report = read_credentials(profile.user_id, user.id) if failures < GIVE_UP_AFTER else None
        failures = 0 if report else failures + 1
        verified = {s.lower() for s in report.verified_skills} if report else None
        results.append({
            "candidate_id": profile.user_id,
            "verified_skills": sorted(verified or []),
            "credential_check": "ok" if report else "unavailable",
            **score(profile, verified, criteria, SCORE_WEIGHTS),
        })
        audit.record(db, "candidate.evaluated", actor=user, candidate_id=profile.user_id)

    if any(r["credential_check"] == "unavailable" for r in results):
        warnings.append("Some credentials could not be checked, so those candidates score lower than they might.")

    # Ties: more verified skills first, then the older account, so order is stable.
    results.sort(key=lambda r: (-r["score"], -len(r["verified_skills"]), r["candidate_id"]))
    saved = AgentSearch(recruiter_id=user.id, criteria=criteria.model_dump(), results=results[:criteria.limit])
    db.add(saved)
    audit.record(db, "agent.search", actor=user, detail=f"eligible={len(eligible)}")
    db.commit()
    return _present(db, user, saved, len(eligible), warnings)


def load_search(db: Session, user: User, search_id: int) -> dict | None:
    saved = db.get(AgentSearch, search_id)
    if saved is None or saved.recruiter_id != user.id:
        return None
    result = _present(db, user, saved, len(saved.results), [])
    db.commit()
    return result


def _present(db: Session, user: User, saved: AgentSearch, eligible: int, warnings: list[str]) -> dict:
    """Join names at read time, dropping anyone who has since withdrawn consent."""
    profiles = {p.user_id: p for p in visible_profiles(db)}
    shortlisted = {r.candidate_id for r in
                   db.query(ShortlistEntry.candidate_id).filter(ShortlistEntry.recruiter_id == user.id)}
    results = []
    for row in saved.results:
        profile = profiles.get(row["candidate_id"])
        if profile is None:
            continue
        results.append({**row, "name": profile.name, "graduation_year": profile.graduation_year,
                        "availability": profile.availability, "shortlisted": profile.user_id in shortlisted})
        audit.record(db, "candidate.listed", actor=user, candidate_id=profile.user_id, detail=f"search {saved.id}")
    db.commit()
    return {"search_id": saved.id, "criteria": saved.criteria, "eligible": eligible,
            "warnings": warnings, "results": results}
