from __future__ import annotations

from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..config import get_settings
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import User
from ..schemas import SettingsOut, SettingsPatch
from ..services.settings_store import get_all_settings, set_setting

router = APIRouter(prefix="/settings", tags=["settings"])


def _current(db: Session) -> SettingsOut:
    values = get_all_settings(db)
    return SettingsOut(
        site_name=values["site_name"],
        timezone=values["timezone"],
        theme=values["theme"],
        version=get_settings().version,
    )


@router.get("", response_model=SettingsOut)
def get_settings_api(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> SettingsOut:
    return _current(db)


@router.patch("", response_model=SettingsOut)
def patch_settings(
    payload: SettingsPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SettingsOut:
    data = payload.model_dump(exclude_unset=True)
    if "timezone" in data and data["timezone"] is not None:
        try:
            ZoneInfo(data["timezone"])
        except Exception:
            api_error(400, "INVALID_TIMEZONE", "无效的时区")
    if "site_name" in data and data["site_name"] is not None:
        data["site_name"] = data["site_name"].strip()
        if not data["site_name"]:
            api_error(400, "INVALID_NAME", "站点名称不能为空")
    changed: dict[str, str] = {}
    for key, value in data.items():
        if value is None:
            continue
        set_setting(db, key, str(value))
        changed[key] = str(value)
    log_audit(db, user=user, action="settings.update", resource_type="settings", summary="更新系统设置", detail=changed)
    db.commit()
    return _current(db)
