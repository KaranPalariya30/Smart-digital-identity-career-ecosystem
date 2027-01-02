"""Read one candidate's credentials with a 60-second signed grant.

Call only after checking the recruiter's login and the candidate's consent.
"""
import logging
import time

import httpx
import jwt
from pydantic import ValidationError

from app.config import CHAIN_URL, CREDENTIAL_GRANT_SECRET
from app.schemas import CredentialReport

log = logging.getLogger("talent.blockchain")


def read_credentials(candidate_id: int, recruiter_id: int) -> CredentialReport | None:
    """None means the check could not be done. Nothing is then treated as verified."""
    if len(CREDENTIAL_GRANT_SECRET) < 32:
        log.warning("CREDENTIAL_GRANT_SECRET is not set; credentials cannot be read")
        return None
    issued = int(time.time())
    grant = jwt.encode(
        {"purpose": "credential_read", "sub": str(candidate_id), "actor": str(recruiter_id),
         "iat": issued, "exp": issued + 60},
        CREDENTIAL_GRANT_SECRET, algorithm="HS256",
    )
    try:
        response = httpx.get(
            f"{CHAIN_URL}/api/blockchain/internal/candidates/{candidate_id}/credentials",
            headers={"Authorization": f"Bearer {grant}"}, timeout=15,
        )
        response.raise_for_status()
        return CredentialReport.model_validate(response.json())
    except (httpx.HTTPError, ValidationError, ValueError):
        log.exception("could not read credentials for candidate %s", candidate_id)
        return None
