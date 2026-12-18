from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import yaml
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import CommandHistory, CommandTemplate, User
from ..schemas import (
    CommandHistoryOut,
    CommandRenderIn,
    CommandRenderOut,
    CommandTemplateIn,
    CommandTemplateOut,
    CommandTemplateUpdate,
    TemplateImportIn,
    TemplateImportOut,
)
from ..services import command_render
from ..services.command_render import ParamValidationError

router = APIRouter(tags=["commands"], dependencies=[Depends(get_current_user)])

VENDOR_ORDER = {"huawei": 0, "h3c": 1, "cisco": 2, "ruijie": 3}
SLUG_RE = command_render.SLUG_RE

EXPORT_FIELDS = (
    "slug", "name", "vendor", "platform", "category", "keywords", "description", "params",
    "body", "clean_body", "risk_level", "risk_note", "examples", "version", "author",
)


def _template_fields(payload: CommandTemplateIn | CommandTemplateUpdate, exclude: set[str] | None = None) -> dict[str, Any]:
    data = payload.model_dump(exclude_unset=True, exclude=exclude or set())
    return data


def _import_items(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict) and isinstance(data.get("templates"), list):
        items = data["templates"]
    elif isinstance(data, dict) and (data.get("slug") or data.get("body")):
        items = [data]
    else:
        raise ValueError("导入内容格式不正确：需要模板数组，或包含 templates 数组的对象")
    return [it for it in items if isinstance(it, dict)]


def _import_templates(db: Session, data: Any, mode: str) -> TemplateImportOut:
    result = TemplateImportOut()
    try:
        items = _import_items(data)
    except ValueError as exc:
        api_error(400, "IMPORT_FAILED", str(exc))
        raise  # unreachable
    for raw in items:
        try:
            payload = CommandTemplateIn.model_validate(raw)
        except Exception:  # noqa: BLE001
            result.skipped += 1
            continue
        slug = (payload.slug or "").strip() or f"custom-{uuid4().hex[:8]}"
        if not SLUG_RE.match(slug):
            result.skipped += 1
            continue
        try:
            command_render.validate_template(payload.params, payload.body, payload.clean_body)
        except ValueError:
            result.skipped += 1
            continue
        fields = _template_fields(payload, exclude={"slug"})
        existing = db.scalar(select(CommandTemplate).where(CommandTemplate.slug == slug))
        if existing is not None:
            if existing.is_builtin or mode == "skip":
                result.skipped += 1
                continue
            for key, value in fields.items():
                setattr(existing, key, value)
            result.updated += 1
        else:
            db.add(CommandTemplate(slug=slug, is_builtin=False, **fields))
            result.created += 1
        db.flush()
    return result


@router.get("/command-templates", response_model=list[CommandTemplateOut])
def list_templates(
    q: str | None = None,
    vendor: str | None = None,
    category: str | None = None,
    include_disabled: bool = False,
    db: Session = Depends(get_db),
) -> list[CommandTemplate]:
    stmt = select(CommandTemplate)
    if not include_disabled:
        stmt = stmt.where(CommandTemplate.enabled.is_(True))
    if vendor:
        stmt = stmt.where(CommandTemplate.vendor == vendor)
    if category:
        stmt = stmt.where(CommandTemplate.category == category)
    items = list(db.scalars(stmt).all())
    if q and q.strip():
        needle = q.strip().lower()

        def matches(t: CommandTemplate) -> bool:
            haystack = " ".join(
                [t.name or "", t.description or "", " ".join(t.keywords or []), t.slug or "", t.platform or ""]
            ).lower()
            return needle in haystack

        items = [t for t in items if matches(t)]
    items.sort(key=lambda t: (VENDOR_ORDER.get(t.vendor, 99), t.category or "", t.name or "", t.id))
    return items


@router.get("/command-templates/export")
def export_templates(scope: str = "custom", db: Session = Depends(get_db)) -> JSONResponse:
    stmt = select(CommandTemplate).order_by(CommandTemplate.id)
    if scope != "all":
        stmt = stmt.where(CommandTemplate.is_builtin.is_(False))
    templates = db.scalars(stmt).all()
    payload = {
        "app": "OpsDock",
        "kind": "command-templates",
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "templates": [{k: getattr(t, k) for k in EXPORT_FIELDS} for t in templates],
    }
    filename = "opsdock-command-templates-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
    return JSONResponse(content=payload, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/command-templates/import", response_model=TemplateImportOut)
def import_templates(
    payload: TemplateImportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> TemplateImportOut:
    result = _import_templates(db, payload.data, payload.mode)
    log_audit(
        db, user=user, action="command_template.import", resource_type="command_template",
        summary=f"导入模板：新增 {result.created}，更新 {result.updated}，跳过 {result.skipped}",
    )
    db.commit()
    return result


@router.post("/command-templates/import-file", response_model=TemplateImportOut)
async def import_templates_file(
    file: UploadFile = File(...),
    mode: str = Form("skip"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TemplateImportOut:
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        api_error(400, "FILE_TOO_LARGE", "模板文件不能超过 2MB")
    try:
        data = yaml.safe_load(raw.decode("utf-8", errors="ignore"))
    except Exception as exc:  # noqa: BLE001
        api_error(400, "IMPORT_FAILED", f"文件解析失败（需为 JSON 或 YAML）：{exc}")
        raise
    result = _import_templates(db, data, mode if mode in ("skip", "overwrite") else "skip")
    log_audit(
        db, user=user, action="command_template.import", resource_type="command_template",
        summary=f"导入模板文件：新增 {result.created}，更新 {result.updated}，跳过 {result.skipped}",
    )
    db.commit()
    return result


@router.get("/command-templates/{template_id}", response_model=CommandTemplateOut)
def get_template(template_id: int, db: Session = Depends(get_db)) -> CommandTemplate:
    tpl = db.get(CommandTemplate, template_id)
    if tpl is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "模板不存在")
    return tpl  # type: ignore[return-value]


@router.post("/command-templates", response_model=CommandTemplateOut, status_code=201)
def create_template(
    payload: CommandTemplateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> CommandTemplate:
    slug = (payload.slug or "").strip() or f"custom-{uuid4().hex[:8]}"
    if not SLUG_RE.match(slug):
        api_error(400, "INVALID_SLUG", "slug 只能包含小写字母、数字和连字符（2-80 位）")
    if db.scalar(select(CommandTemplate).where(CommandTemplate.slug == slug)) is not None:
        api_error(409, "SLUG_EXISTS", f"slug 已存在：{slug}")
    try:
        command_render.validate_template(payload.params, payload.body, payload.clean_body)
    except ValueError as exc:
        api_error(400, "INVALID_TEMPLATE", str(exc))
    fields = _template_fields(payload, exclude={"slug"})
    tpl = CommandTemplate(slug=slug, is_builtin=False, **fields)
    db.add(tpl)
    db.flush()
    log_audit(
        db, user=user, action="command_template.create", resource_type="command_template", resource_id=tpl.id,
        summary=f"新建命令模板「{tpl.name}」（{tpl.vendor}）",
    )
    db.commit()
    db.refresh(tpl)
    return tpl


@router.patch("/command-templates/{template_id}", response_model=CommandTemplateOut)
def update_template(
    template_id: int, payload: CommandTemplateUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> CommandTemplate:
    tpl = db.get(CommandTemplate, template_id)
    if tpl is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "模板不存在")
    fields = payload.model_dump(exclude_unset=True)
    for key in list(fields.keys()):
        if fields[key] is None and key != "clean_body":
            fields.pop(key)

    if tpl.is_builtin:
        if set(fields.keys()) - {"enabled"}:
            api_error(400, "BUILTIN_READONLY", "内置模板不可修改，请先克隆为自定义模板后再编辑")
        if "enabled" in fields:
            tpl.enabled = bool(fields["enabled"])
        log_audit(
            db, user=user, action="command_template.update", resource_type="command_template", resource_id=tpl.id,
            summary=f"内置模板「{tpl.name}」{'启用' if tpl.enabled else '停用'}",
        )
        db.commit()
        db.refresh(tpl)
        return tpl

    if "slug" in fields:
        slug = str(fields.pop("slug") or "").strip()
        if slug and slug != tpl.slug:
            if not SLUG_RE.match(slug):
                api_error(400, "INVALID_SLUG", "slug 只能包含小写字母、数字和连字符（2-80 位）")
            if db.scalar(select(CommandTemplate).where(CommandTemplate.slug == slug, CommandTemplate.id != tpl.id)) is not None:
                api_error(409, "SLUG_EXISTS", f"slug 已存在：{slug}")
            tpl.slug = slug
    if {"params", "body", "clean_body"} & set(fields.keys()):
        try:
            command_render.validate_template(
                fields.get("params", tpl.params), fields.get("body", tpl.body), fields.get("clean_body", tpl.clean_body)
            )
        except ValueError as exc:
            api_error(400, "INVALID_TEMPLATE", str(exc))
    for key, value in fields.items():
        setattr(tpl, key, value)
    log_audit(
        db, user=user, action="command_template.update", resource_type="command_template", resource_id=tpl.id,
        summary=f"修改命令模板「{tpl.name}」",
    )
    db.commit()
    db.refresh(tpl)
    return tpl


@router.delete("/command-templates/{template_id}")
def delete_template(
    template_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    tpl = db.get(CommandTemplate, template_id)
    if tpl is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "模板不存在")
    if tpl.is_builtin:
        api_error(400, "BUILTIN_READONLY", "内置模板不可删除，可以停用或克隆后修改")
    name = tpl.name
    db.delete(tpl)
    log_audit(
        db, user=user, action="command_template.delete", resource_type="command_template", resource_id=template_id,
        summary=f"删除命令模板「{name}」",
    )
    db.commit()
    return {"ok": True}


@router.post("/command-templates/{template_id}/clone", response_model=CommandTemplateOut, status_code=201)
def clone_template(
    template_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> CommandTemplate:
    src = db.get(CommandTemplate, template_id)
    if src is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "模板不存在")
    fields = {k: getattr(src, k) for k in EXPORT_FIELDS if k != "slug"}
    fields["name"] = (src.name + "（副本）")[:128]
    slug = f"custom-{uuid4().hex[:8]}"
    tpl = CommandTemplate(slug=slug, is_builtin=False, enabled=True, **fields)
    db.add(tpl)
    db.flush()
    log_audit(
        db, user=user, action="command_template.clone", resource_type="command_template", resource_id=tpl.id,
        summary=f"克隆模板「{src.name}」→「{tpl.name}」",
    )
    db.commit()
    db.refresh(tpl)
    return tpl


@router.post("/command-templates/{template_id}/render", response_model=CommandRenderOut)
def render_template(
    template_id: int, payload: CommandRenderIn, db: Session = Depends(get_db)
) -> CommandRenderOut:
    tpl = db.get(CommandTemplate, template_id)
    if tpl is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "模板不存在")
    if not tpl.enabled:
        api_error(400, "TEMPLATE_DISABLED", "该模板已停用")
    try:
        annotated, clean, cleaned = command_render.render_template(tpl, payload.params)
    except ParamValidationError as exc:
        api_error(400, "INVALID_PARAMS", str(exc))
        raise
    except ValueError as exc:
        api_error(400, "RENDER_ERROR", str(exc))
        raise
    db.add(
        CommandHistory(
            template_id=tpl.id, template_name=tpl.name, vendor=tpl.vendor, params=cleaned, output=annotated,
            source="template",
        )
    )
    db.commit()
    return CommandRenderOut(
        annotated=annotated, clean=clean, template_id=tpl.id, template_name=tpl.name,
        vendor=tpl.vendor, risk_level=tpl.risk_level, risk_note=tpl.risk_note or "",
    )


@router.get("/command-history", response_model=list[CommandHistoryOut])
def list_command_history(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)) -> list[CommandHistory]:
    return list(
        db.scalars(
            select(CommandHistory).order_by(CommandHistory.created_at.desc(), CommandHistory.id.desc()).limit(limit)
        ).all()
    )


@router.delete("/command-history")
def clear_command_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    db.execute(delete(CommandHistory))
    log_audit(db, user=user, action="command_history.clear", resource_type="command_history", summary="清空命令生成历史")
    db.commit()
    return {"ok": True}
