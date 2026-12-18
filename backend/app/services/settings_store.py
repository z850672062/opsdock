from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Setting

DEFAULTS: dict[str, str] = {
    "site_name": "OpsDock",
    "timezone": "Asia/Shanghai",
    "theme": "system",
}


def get_setting(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    return row.value if row is not None else DEFAULTS.get(key, "")


def get_all_settings(db: Session) -> dict[str, str]:
    out = dict(DEFAULTS)
    for row in db.scalars(select(Setting)).all():
        out[row.key] = row.value
    return out


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value
