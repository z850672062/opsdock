from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import SESSION_COOKIE, verify_session_token


def api_error(status_code: int, code: str, message: str) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message})


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        api_error(401, "UNAUTHORIZED", "未登录或会话已过期")
    data = verify_session_token(token)
    if data is None:
        api_error(401, "UNAUTHORIZED", "未登录或会话已过期")
    uid, sv = data
    user = db.get(User, uid)
    if user is None or not user.is_active or user.session_version != sv:
        api_error(401, "UNAUTHORIZED", "会话已失效，请重新登录")
    return user  # type: ignore[return-value]


def get_client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
