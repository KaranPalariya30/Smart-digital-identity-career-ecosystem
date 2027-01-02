"""Skill detection, reusing the resume service's matcher and skill list."""
import logging

import httpx

from app.config import RESUME_URL

log = logging.getLogger("talent.resume")


class ResumeServiceError(RuntimeError):
    pass


def detect_skills(text: str, token: str) -> list[str]:
    if not text.strip():
        return []
    try:
        response = httpx.post(
            f"{RESUME_URL}/api/v1/roles/recommend/text",
            json={"resume_text": text, "top_k": 1},
            headers={"Authorization": f"Bearer {token}"}, timeout=10,
        )
        response.raise_for_status()
        return list(response.json()["detected_skills"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        log.exception("skill detection failed")
        raise ResumeServiceError from exc
