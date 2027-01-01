"""Ask the auth service who is calling.

This service holds no JWT secret: /api/auth/me also rejects tokens revoked by a
password reset, deactivated accounts and changed roles.
"""
from dataclasses import dataclass

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import audit
from app.config import AUTH_URL
from app.database import get_db

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    id: int
    name: str
    role: str


def _deny(db: Session, request: Request, status: int, reason: str, actor: User | None = None):
    audit.record(db, "access.denied", actor=actor, outcome="denied",
                 detail=f"{request.method} {request.url.path}: {reason}")
    db.commit()
    return HTTPException(status, reason)


def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise _deny(db, request, 401, "Missing authentication token")
    try:
        response = httpx.get(f"{AUTH_URL}/api/auth/me", timeout=5,
                             headers={"Authorization": f"Bearer {credentials.credentials}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service is unavailable")
    if response.status_code in (401, 403):
        raise _deny(db, request, 401, "Invalid or expired token")
    if response.status_code != 200:
        raise HTTPException(503, "Authentication service is unavailable")
    data = response.json()
    return User(id=data["id"], name=data["name"], role=data["role"])


def require_role(role: str):
    def checker(request: Request, user: User = Depends(require_user),
                db: Session = Depends(get_db)) -> User:
        if user.role != role:
            raise _deny(db, request, 403, "You do not have permission to access this resource", user)
        return user

    return checker
