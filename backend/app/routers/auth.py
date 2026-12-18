from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..config import get_settings
from ..database import get_db
from ..deps import api_error, get_client_ip, get_current_user
from ..models import User
from ..schemas import AuthStatusOut, ChangePasscodeIn, PasscodeIn, UserOut
from ..security import SESSION_COOKIE, create_session_token, hash_password, verify_password
from ..services.settings_store import get_all_settings

router = APIRouter(prefix="/auth", tags=["auth"])

_failures: dict[str, list[float]] = {}
MAX_FAILS = 5
WINDOW_SECONDS = 300.0


def _admin(db: Session) -> User | None:
    return db.scalar(select(User).where(User.username == "admin"))


def _set_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    token = create_session_token(user.id, user.session_version)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _recent_failures(ip: str) -> list[float]:
    now = time.time()
    items = [t for t in _failures.get(ip, []) if now - t < WINDOW_SECONDS]
    _failures[ip] = items
    return items


@router.get("/status", response_model=AuthStatusOut)
def auth_status(db: Session = Depends(get_db)) -> AuthStatusOut:
    admin = _admin(db)
    values = get_all_settings(db)
    return AuthStatusOut(
        initialized=bool(admin and admin.password_hash),
        site_name=values.get("site_name", "OpsDock"),
        version=get_settings().version,
    )


@router.post("/init", response_model=UserOut)
def init_admin(payload: PasscodeIn, response: Response, db: Session = Depends(get_db)) -> User:
    admin = _admin(db)
    if admin and admin.password_hash:
        api_error(409, "ALREADY_INITIALIZED", "系统已初始化，请直接登录")
    if admin is None:
        admin = User(username="admin", display_name="管理员", role="admin")
        db.add(admin)
    admin.password_hash = hash_password(payload.passcode)
    admin.session_version = 1
    db.flush()
    log_audit(db, user=admin, action="auth.init", resource_type="user", resource_id=admin.id, summary="初始化管理员口令")
    db.commit()
    db.refresh(admin)
    _set_cookie(response, admin)
    return admin


@router.post("/login", response_model=UserOut)
def login(payload: PasscodeIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    ip = get_client_ip(request)
    if len(_recent_failures(ip)) >= MAX_FAILS:
        api_error(429, "TOO_MANY_ATTEMPTS", "尝试次数过多，请 5 分钟后再试")
    admin = _admin(db)
    if admin is None or not admin.password_hash:
        api_error(400, "NOT_INITIALIZED", "系统尚未初始化")
    if not verify_password(admin.password_hash, payload.passcode):
        _failures.setdefault(ip, []).append(time.time())
        log_audit(db, username="admin", action="auth.login", resource_type="user", resource_id=admin.id, summary="登录失败：口令错误", result="failed")
        db.commit()
        api_error(401, "INVALID_PASSCODE", "口令错误")
    _failures.pop(ip, None)
    log_audit(db, user=admin, action="auth.login", resource_type="user", resource_id=admin.id, summary="登录成功")
    db.commit()
    _set_cookie(response, admin)
    return admin


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    admin = _admin(db)
    if admin:
        log_audit(db, user=admin, action="auth.logout", resource_type="user", resource_id=admin.id, summary="退出登录")
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/change-passcode", response_model=UserOut)
def change_passcode(
    payload: ChangePasscodeIn,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    if not verify_password(user.password_hash, payload.old_passcode):
        api_error(400, "INVALID_PASSCODE", "原口令不正确")
    user.password_hash = hash_password(payload.new_passcode)
    user.session_version = (user.session_version or 1) + 1
    db.flush()
    log_audit(db, user=user, action="auth.change_passcode", resource_type="user", resource_id=user.id, summary="修改管理员口令")
    db.commit()
    db.refresh(user)
    _set_cookie(response, user)
    return user
