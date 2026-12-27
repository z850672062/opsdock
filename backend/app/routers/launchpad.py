from __future__ import annotations

import io
import secrets
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import LocalTool, Setting, User, utcnow
from ..schemas import (
    AgentConfigOut,
    LaunchReportIn,
    LocalToolIn,
    LocalToolOut,
    LocalToolUpdate,
)
from ..services.settings_store import get_setting, set_setting

router = APIRouter(prefix="/launchpad", tags=["launchpad"], dependencies=[Depends(get_current_user)])

LAUNCHER_PORT = 18765
LAUNCHER_TOKEN_KEY = "launcher_token"
LAUNCHER_SEEDED_KEY = "launcher_seeded"

PRESET_TOOLS: list[dict] = [
    {
        "name": "CrystalDiskInfo", "category": "磁盘检测", "icon": "💽",
        "description": "硬盘 S.M.A.R.T. 健康状态查看", "target_type": "exe",
        "path": r"%ProgramFiles%\CrystalDiskInfo\DiskInfo64.exe", "run_as_admin": True,
    },
    {
        "name": "CrystalDiskMark", "category": "磁盘检测", "icon": "📊",
        "description": "磁盘读写速度测速", "target_type": "exe",
        "path": r"%ProgramFiles%\CrystalDiskMark\DiskMark64.exe",
    },
    {
        "name": "AIDA64 Extreme", "category": "硬件检测", "icon": "🖥️",
        "description": "硬件信息 / 传感器 / 压力测试", "target_type": "exe",
        "path": r"%ProgramFiles%\AIDA64 Extreme\aida64.exe", "run_as_admin": True,
    },
    {
        "name": "Wireshark", "category": "抓包分析", "icon": "🦈",
        "description": "网络抓包与协议分析", "target_type": "exe",
        "path": r"%ProgramFiles%\Wireshark\Wireshark.exe",
    },
]


def _launcher_dir() -> Path:
    """仓库/镜像中的 launcher 脚本目录（本地开发: <repo>/launcher；容器: /app/launcher）。"""
    here = Path(__file__).resolve()
    candidates = [here.parents[3] / "launcher", here.parents[2] / "launcher"]
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


def seed_local_tools(db: Session) -> int:
    """首次启动时写入常用软件示例（只执行一次，用 Setting launcher_seeded 标记）。"""
    if get_setting(db, LAUNCHER_SEEDED_KEY) == "1":
        return 0
    count = db.scalar(select(func.count()).select_from(LocalTool)) or 0
    created = 0
    if count == 0:
        for i, item in enumerate(PRESET_TOOLS):
            db.add(LocalTool(sort_order=i, **item))
            created += 1
    set_setting(db, LAUNCHER_SEEDED_KEY, "1")
    db.commit()
    return created


def _tool_out(t: LocalTool) -> LocalToolOut:
    return LocalToolOut.model_validate(t)


def _validate_tool(fields: dict) -> None:
    ttype = fields.get("target_type") or "exe"
    path = str(fields.get("path") or "").strip()
    if not path:
        api_error(400, "INVALID_TOOL", "启动路径 / 地址不能为空")
    if ttype == "url":
        parsed = urlparse(path)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            api_error(400, "INVALID_TOOL", "URL 需以 http:// 或 https:// 开头")


def _get_tool(db: Session, tool_id: int) -> LocalTool:
    t = db.get(LocalTool, tool_id)
    if t is None:
        api_error(404, "TOOL_NOT_FOUND", "本地工具不存在")
    return t


def _get_or_create_token(db: Session) -> str:
    token = get_setting(db, LAUNCHER_TOKEN_KEY).strip()
    if not token:
        token = secrets.token_urlsafe(24)
        set_setting(db, LAUNCHER_TOKEN_KEY, token)
        db.commit()
    return token


def _agent_config(db: Session, token: str) -> AgentConfigOut:
    return AgentConfigOut(
        token=token, port=LAUNCHER_PORT, helper_base=f"http://127.0.0.1:{LAUNCHER_PORT}",
        download_url="/api/v1/launchpad/agent/download", platform="windows",
    )


# ---------------------------------------------------------------- tools CRUD

@router.get("/tools", response_model=list[LocalToolOut])
def list_tools(db: Session = Depends(get_db)) -> list[LocalToolOut]:
    rows = db.scalars(
        select(LocalTool).order_by(LocalTool.pinned.desc(), LocalTool.sort_order.asc(), LocalTool.id.asc())
    ).all()
    return [_tool_out(t) for t in rows]


@router.post("/tools", response_model=LocalToolOut, status_code=201)
def create_tool(payload: LocalToolIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LocalToolOut:
    fields = payload.model_dump()
    fields["name"] = fields["name"].strip()
    fields["path"] = fields["path"].strip()
    _validate_tool(fields)
    max_order = db.scalar(select(func.max(LocalTool.sort_order))) or 0
    tool = LocalTool(**fields, sort_order=int(max_order) + 1)
    db.add(tool)
    db.flush()
    log_audit(db, user=user, action="launchpad.tool.create", resource_type="local_tool", resource_id=tool.id,
              summary=f"新增本地工具「{tool.name}」")
    db.commit()
    db.refresh(tool)
    return _tool_out(tool)


@router.post("/tools/seed-presets", response_model=dict)
def add_preset_tools(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    existing = {t.name.strip().lower() for t in db.scalars(select(LocalTool)).all()}
    max_order = db.scalar(select(func.max(LocalTool.sort_order))) or 0
    added = 0
    for item in PRESET_TOOLS:
        if item["name"].strip().lower() in existing:
            continue
        max_order += 1
        db.add(LocalTool(sort_order=int(max_order), **item))
        added += 1
    if added:
        log_audit(db, user=user, action="launchpad.tool.seed", resource_type="local_tool",
                  summary=f"添加示例本地工具（{added} 个）")
        db.commit()
    return {"ok": True, "added": added}


@router.patch("/tools/{tool_id}", response_model=LocalToolOut)
def update_tool(
    tool_id: int, payload: LocalToolUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> LocalToolOut:
    tool = _get_tool(db, tool_id)
    fields = payload.model_dump(exclude_unset=True)
    if fields.get("name") is not None:
        fields["name"] = str(fields["name"]).strip()
        if not fields["name"]:
            api_error(400, "INVALID_TOOL", "名称不能为空")
    if fields.get("category") is not None:
        fields["category"] = str(fields["category"]).strip() or "常用软件"
    if fields.get("icon") is not None:
        fields["icon"] = str(fields["icon"]).strip()[:16] or "🧰"
    if fields.get("path") is not None:
        fields["path"] = str(fields["path"]).strip()
    merged = {
        "target_type": fields.get("target_type") or tool.target_type,
        "path": fields.get("path") if "path" in fields else tool.path,
    }
    _validate_tool(merged)
    for k, v in fields.items():
        setattr(tool, k, v)
    log_audit(db, user=user, action="launchpad.tool.update", resource_type="local_tool", resource_id=tool.id,
              summary=f"修改本地工具「{tool.name}」")
    db.commit()
    db.refresh(tool)
    return _tool_out(tool)


@router.delete("/tools/{tool_id}")
def delete_tool(tool_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    tool = _get_tool(db, tool_id)
    name = tool.name
    db.delete(tool)
    log_audit(db, user=user, action="launchpad.tool.delete", resource_type="local_tool", resource_id=tool_id,
              summary=f"删除本地工具「{name}」")
    db.commit()
    return {"ok": True}


@router.post("/tools/{tool_id}/launched", response_model=dict)
def report_launched(
    tool_id: int, payload: LaunchReportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    tool = _get_tool(db, tool_id)
    if payload.ok:
        tool.launch_count = int(tool.launch_count or 0) + 1
        tool.last_launched_at = utcnow()
    log_audit(
        db, user=user, action="launchpad.launch", resource_type="local_tool", resource_id=tool.id,
        summary=("启动本地工具「" if payload.ok else "启动本地工具失败「") + tool.name + "」"
        + (f"：{payload.message[:200]}" if (not payload.ok and payload.message) else ""),
        detail={"tool": tool.name, "target_type": tool.target_type, "path": tool.path, "ok": payload.ok,
                "message": payload.message[:300]},
        result="success" if payload.ok else "failed",
    )
    db.commit()
    return {"ok": True, "launch_count": tool.launch_count}


# ---------------------------------------------------------------- local launcher agent

@router.get("/agent-config", response_model=AgentConfigOut)
def get_agent_config(db: Session = Depends(get_db)) -> AgentConfigOut:
    return _agent_config(db, _get_or_create_token(db))


@router.post("/agent-config/rotate", response_model=AgentConfigOut)
def rotate_agent_token(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AgentConfigOut:
    token = secrets.token_urlsafe(24)
    set_setting(db, LAUNCHER_TOKEN_KEY, token)
    log_audit(db, user=user, action="launchpad.agent.rotate", resource_type="setting",
              summary="重置本机启动助手令牌（旧令牌立即失效，需要在各电脑重新安装助手）")
    db.commit()
    return _agent_config(db, token)


@router.get("/agent/download")
def download_agent() -> Response:
    src = _launcher_dir()
    if not src.is_dir():
        api_error(404, "AGENT_FILES_MISSING", "服务器上未找到启动助手脚本（launcher 目录）")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src.iterdir()):
            if f.is_file():
                zf.write(f, f.name)
    return Response(
        content=buf.getvalue(), media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=opsdock-launcher.zip"},
    )
