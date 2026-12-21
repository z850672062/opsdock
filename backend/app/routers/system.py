from __future__ import annotations

import zipfile
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..config import get_settings, resolved_database_url
from ..database import get_db
from ..deps import get_current_user
from ..models import AuditLog, Category, Link, User
from ..schemas import SystemInfoOut

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": get_settings().version}


@router.get("/system/info", response_model=SystemInfoOut)
def system_info(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> SystemInfoOut:
    def count(model, *where) -> int:
        stmt = select(func.count()).select_from(model)
        for w in where:
            stmt = stmt.where(w)
        return db.scalar(stmt) or 0

    return SystemInfoOut(
        version=get_settings().version,
        links=count(Link, Link.kind == "portal"),
        tools=count(Link, Link.kind == "tool"),
        categories=count(Category),
        audits=count(AuditLog),
    )


@router.get("/system/backup")
def system_backup(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FileResponse:
    settings = get_settings()
    data_path = settings.data_path
    db.commit()
    if resolved_database_url(settings).startswith("sqlite"):
        try:
            db.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
            db.commit()
        except Exception:
            db.rollback()
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_path = data_path / "backups" / f"opsdock-backup-{ts}.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    is_sqlite = resolved_database_url(settings).startswith("sqlite")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if is_sqlite:
            db_file = data_path / "opsdock.db"
            if db_file.exists():
                zf.write(db_file, "opsdock.db")
        else:
            # MySQL / PostgreSQL：把全部表导出为 JSON 放进备份包
            import json

            from .. import models as _models  # noqa: F401
            from ..database import Base

            dump: dict[str, list[dict]] = {}
            for table in Base.metadata.sorted_tables:
                rows = db.execute(select(table)).mappings().all()
                dump[table.name] = [dict(r) for r in rows]
            zf.writestr("database_dump.json", json.dumps(dump, ensure_ascii=False, default=str))
        uploads = data_path / "uploads"
        if uploads.exists():
            for path in uploads.rglob("*"):
                if path.is_file():
                    zf.write(path, f"uploads/{path.relative_to(uploads).as_posix()}")
    log_audit(db, user=user, action="system.backup", resource_type="system", summary="导出数据备份")
    db.commit()
    return FileResponse(path=str(zip_path), filename=zip_path.name, media_type="application/zip")
