from sqlalchemy.orm import Session

from app.database import AuditLog


def record(db: Session, action: str, *, actor=None, candidate_id: int | None = None,
           outcome: str = "allowed", detail: str | None = None) -> None:
    """Add an audit row. The caller commits, so it is saved with the change it describes."""
    db.add(AuditLog(
        action=action,
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else None,
        candidate_id=candidate_id,
        outcome=outcome,
        detail=detail[:255] if detail else None,
    ))
