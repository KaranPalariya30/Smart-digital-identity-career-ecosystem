"""Read one candidate's credentials, each checked against the chain.

Verification is the existing public verify function, called without a file: it
confirms that the stored record still matches the chain and is not revoked.
It does not re-check the original document.
"""
import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.blockchain_client import BlockchainClient, get_blockchain_client
from app.database import Credential, get_db
from app.grants import require_grant
from app.routers.credentials import verify_credential

log = logging.getLogger("blockchain.internal")

router = APIRouter(prefix="/api/blockchain/internal", tags=["internal"])


class CandidateCredential(BaseModel):
    credential_id: str
    certificate_name: str
    certificate_type: str | None
    issued_at: str
    status: str          # VERIFIED, REVOKED, INVALID, NOT_FOUND, DEPLOYMENT_MISMATCH, UNVERIFIABLE
    issuer: str | None   # issuer wallet, as recorded on chain
    skills: list[str]    # attested by the issuer; stored off chain


class CandidateCredentials(BaseModel):
    user_id: str
    verified_skills: list[str]
    credentials: list[CandidateCredential]


def optional_blockchain_client() -> BlockchainClient | None:
    """None when the chain or deployment file is missing, so records can still be listed."""
    try:
        return get_blockchain_client()
    except Exception:
        log.exception("blockchain client unavailable")
        return None


@router.get("/candidates/{user_id}/credentials", response_model=CandidateCredentials)
async def candidate_credentials(
    user_id: str,
    actor: str = Depends(require_grant),
    db: Session = Depends(get_db),
    client: BlockchainClient | None = Depends(optional_blockchain_client),
):
    rows = (
        db.query(Credential)
        .filter(Credential.user_id == user_id)
        .order_by(Credential.issued_at.desc())
        .all()
    )
    items, verified_skills = [], set()
    for row in rows:
        status, issuer = "UNVERIFIABLE", None
        if client is not None:
            try:
                result = await verify_credential(row.credential_id, file=None, db=db, client=client)
                status, issuer = result.status, result.issuer
            except Exception:
                log.exception("could not verify %s", row.credential_id)
        # A record marked revoked here is never reported as verified.
        if status == "VERIFIED" and row.verification_status != "active":
            status = "REVOKED"
        if status == "VERIFIED":
            verified_skills.update(row.skill_list)
        items.append(CandidateCredential(
            credential_id=row.credential_id,
            certificate_name=row.certificate_name,
            certificate_type=row.certificate_type,
            issued_at=row.issued_at.isoformat(),
            status=status,
            issuer=issuer,
            skills=row.skill_list,
        ))
    log.info("credential read: actor=%s candidate=%s count=%d", actor, user_id, len(items))
    return CandidateCredentials(user_id=user_id, verified_skills=sorted(verified_skills), credentials=items)
