from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from .models import AuditLog, User


def log_audit(
    db: Session,
    *,
    action: str,
    user: User | None = None,
    username: str | None = None,
    source: str = "web",
    resource_type: str | None = None,
    resource_id: str | int | None = None,
    summary: str = "",
    detail: dict[str, Any] | None = None,
    result: str = "success",
) -> None:
    """Append an audit record to the session (caller commits)."""
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            username=username or (user.username if user else None),
            source=source,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            summary=summary[:500],
            detail=detail,
            result=result,
        )
    )
