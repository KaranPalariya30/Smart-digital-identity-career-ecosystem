from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import audit
from app.agent.requirements import read_criteria, split_preferred
from app.auth import User, require_role
from app.clients.resume import ResumeServiceError, detect_skills
from app.database import get_db
from app.schemas import RequirementText, Requirements

router = APIRouter(prefix="/api/talent/agent", tags=["agent"])
recruiter = require_role("RECRUITER")


@router.post("/requirements", response_model=Requirements,
             summary="Read skills and eligibility from plain language")
def parse_requirements(
    body: RequirementText,
    user: User = Depends(recruiter),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    db: Session = Depends(get_db),
):
    required_text, preferred_text = split_preferred(body.text)
    try:
        required = detect_skills(required_text, credentials.credentials)
        preferred = detect_skills(preferred_text, credentials.credentials)
    except ResumeServiceError:
        raise HTTPException(503, "Skill detection is unavailable. Check that the resume service is running.")

    criteria = read_criteria(body.text, date.today())
    if not required and not preferred:
        criteria["notes"].append("No known skills were recognised. Add them before searching.")
    # The requirement text itself is not stored.
    audit.record(db, "agent.requirement_parsed", actor=user)
    db.commit()
    return Requirements(
        required_skills=required,
        preferred_skills=[s for s in preferred if s not in required],
        **criteria,
    )
