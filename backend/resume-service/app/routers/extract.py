"""POST /api/v1/extract: structured resume data for a student to review.

Stateless: nothing is stored, and neither the raw text nor contact details are
returned. Unlike the analysis routes, this one always requires a student login,
even when AUTH_ENABLED is off.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth import require_user
from ..core.sections import split_sections
from ..services.analyzer import extract_resume_skills
from .deps import read_resume

MAX_TEXT_CHARS = 100_000


def require_student(claims: dict | None = Depends(require_user)) -> dict:
    if claims is None:
        raise HTTPException(503, "Resume extraction needs AUTH_ENABLED=true and JWT_SECRET.")
    if str(claims.get("role", "")).upper() != "STUDENT":
        raise HTTPException(403, "Only students can extract their own resume.")
    return claims


class ExtractResponse(BaseModel):
    success: bool = True
    skills: list[str]
    projects: list[str]
    experience: list[str]
    education: list[str]
    missing_sections: list[str]


router = APIRouter(prefix="/api/v1", tags=["extraction"], dependencies=[Depends(require_student)])


def _extract(text: str) -> ExtractResponse:
    sections = split_sections(text)
    return ExtractResponse(
        skills=sorted(extract_resume_skills(text)),
        missing_sections=[name for name, lines in sections.items() if not lines],
        **sections,
    )


@router.post("/extract", response_model=ExtractResponse,
             summary="Extract skills, projects, experience and education (students only)")
async def extract_form(resume_file: UploadFile | None = File(None),
                       resume_text: str | None = Form(None)):
    text = await read_resume(resume_file, resume_text)
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(413, "Resume text is too long.")
    return await run_in_threadpool(_extract, text)
