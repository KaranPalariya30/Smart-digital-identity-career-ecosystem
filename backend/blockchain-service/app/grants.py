"""Short-lived, single-candidate grants for reading credentials.

The talent service signs one after it has checked the recruiter's login and the
candidate's consent. A grant names one candidate, lasts at most 60 seconds and
is accepted only by the read endpoint: it cannot issue or revoke anything.

Claims: purpose="credential_read", sub=<candidate user id>,
actor=<recruiter user id>, iat, exp. Signed with HS256.
"""
import logging

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings

log = logging.getLogger("blockchain.grants")

PURPOSE = "credential_read"
MAX_LIFETIME_SECONDS = 60

_bearer = HTTPBearer(auto_error=False)


def _grant_secret() -> str:
    settings = get_settings()
    secret = settings.credential_grant_secret
    reused = secret in (settings.auth_secret_key, settings.service_api_token)
    if len(secret) < 32 or reused:
        raise HTTPException(503, "Credential read grants are not configured (set CREDENTIAL_GRANT_SECRET).")
    return secret


def require_grant(
    user_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    """Allow the request only with a valid grant for this user_id. Returns the actor."""
    secret = _grant_secret()

    def reject(status: int, reason: str) -> HTTPException:
        log.warning("credential read rejected: candidate=%r reason=%s", user_id, reason)
        return HTTPException(status, reason)

    if credentials is None:
        raise reject(401, "Missing credential read grant")
    try:
        claims = jwt.decode(
            credentials.credentials, secret, algorithms=["HS256"],
            options={"require": ["sub", "iat", "exp"]},
        )
    except jwt.PyJWTError:
        raise reject(401, "Invalid or expired grant")

    if claims.get("purpose") != PURPOSE or not claims.get("actor"):
        raise reject(401, "Invalid or expired grant")
    if claims["exp"] - claims["iat"] > MAX_LIFETIME_SECONDS:
        raise reject(401, "Grant lifetime is too long")
    if claims["sub"] != user_id:
        raise reject(403, "Grant is for a different candidate")
    return str(claims["actor"])
