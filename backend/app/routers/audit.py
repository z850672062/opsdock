from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AuditLog, User
from ..schemas import AuditPageOut

router = APIRouter(tags=["audit"], dependencies=[Depends(get_current_user)])


def _parse_dt(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        if len(value) == 10:
            dt = datetime.fromisoformat(value)
            return dt.replace(hour=23, minute=59, second=59) if end else dt
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


@router.get("/audit-logs", response_model=AuditPageOut)
def list_audit_logs(
    action: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AuditPageOut:
    stmt = select(AuditLog)
    if action:
        if action.endswith("."):
            stmt = stmt.where(AuditLog.action.like(f"{action}%"))
        else:
            stmt = stmt.where(AuditLog.action == action)
    start = _parse_dt(from_, end=False)
    end = _parse_dt(to, end=True)
    if start:
        stmt = stmt.where(AuditLog.ts >= start)
    if end:
        stmt = stmt.where(AuditLog.ts <= end)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(AuditLog.ts.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AuditPageOut(items=list(items), total=total, page=page, page_size=page_size)
