from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import func, select, update as sa_update
from sqlalchemy.orm import Session

from ..models import Category, CommandHistory, CommandTemplate, InspectionResult, InspectionRun, InspectionTarget, Link, Topology
from . import command_render, inspection


class ToolError(ValueError):
    """工具执行失败（可读错误会返回给模型）。"""


def _to_int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _clean_url(v: Any) -> str:
    if not isinstance(v, str):
        raise ToolError("URL 不能为空")
    v = v.strip()
    if not (v.lower().startswith("http://") or v.lower().startswith("https://")) or len(v) > 2048:
        raise ToolError("URL 需以 http:// 或 https:// 开头且不超过 2048 字符")
    return v


def _opt_url(v: Any) -> str | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    return _clean_url(v)


def _norm_tags(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        v = [p for p in v.replace("，", ",").split(",")]
    out: list[str] = []
    if isinstance(v, (list, tuple)):
        for item in v:
            t = str(item).strip()[:24]
            if t and t not in out:
                out.append(t)
    return out[:10]


def _link_brief(l: Link) -> dict[str, Any]:
    return {
        "id": l.id, "name": l.name, "url": l.url, "url_internal": l.url_internal,
        "url_external": l.url_external, "description": l.description, "tags": l.tags or [],
        "is_pinned": l.is_pinned, "status": l.status, "click_count": l.click_count, "category_id": l.category_id,
    }


# ---------------------------------------------------------------- read-only handlers

def tool_search_links(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    q = str(args.get("query") or "").strip().lower()
    tag = str(args.get("tag") or "").strip()
    cat_name = str(args.get("category") or "").strip()
    cats = {c.id: c.name for c in db.scalars(select(Category)).all()}
    links = list(db.scalars(select(Link).where(Link.kind == "portal").order_by(Link.sort_order, Link.id)).all())
    out: list[dict[str, Any]] = []
    for l in links:
        if tag and tag not in (l.tags or []):
            continue
        if cat_name and cats.get(l.category_id) != cat_name:
            continue
        if q:
            hay = " ".join([l.name or "", l.url or "", l.description or "", " ".join(l.tags or [])]).lower()
            if q not in hay:
                continue
        d = _link_brief(l)
        d["category"] = cats.get(l.category_id) or "未分类"
        out.append(d)
        if len(out) >= 30:
            break
    return {"total": len(out), "links": out}


def tool_get_link(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    lid = _to_int(args.get("id"))
    link = db.get(Link, lid) if lid is not None else None
    if link is None:
        raise ToolError(f"链接不存在：{args.get('id')}")
    d = _link_brief(link)
    d["created_at"] = link.created_at.isoformat() if link.created_at else None
    return d


def tool_list_tool_links(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    q = str(args.get("query") or "").strip().lower()
    rows = db.scalars(select(Link).where(Link.kind == "tool").order_by(Link.sort_order, Link.id)).all()
    out = []
    for l in rows:
        if q and q not in f"{l.name} {l.url} {l.description or ''}".lower():
            continue
        out.append({"id": l.id, "name": l.name, "url": l.url, "description": l.description})
    return {"total": len(out), "tool_links": out}


def tool_list_command_templates(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    q = str(args.get("query") or "").strip().lower()
    vendor = str(args.get("vendor") or "").strip()
    rows = db.scalars(select(CommandTemplate).where(CommandTemplate.enabled.is_(True)).order_by(CommandTemplate.id)).all()
    out = []
    for t in rows:
        if vendor and t.vendor != vendor:
            continue
        if q:
            hay = " ".join([t.name or "", t.description or "", " ".join(t.keywords or []), t.slug or ""]).lower()
            if q not in hay:
                continue
        out.append({
            "id": t.id, "name": t.name, "vendor": t.vendor, "platform": t.platform, "category": t.category,
            "description": t.description, "keywords": t.keywords or [],
            "params": [{"key": p.get("key"), "label": p.get("label"), "type": p.get("type"), "required": bool(p.get("required")), "default": p.get("default")} for p in (t.params or [])],
        })
        if len(out) >= 60:
            break
    return {"total": len(out), "templates": out}


def tool_render_command_template(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    tid = _to_int(args.get("template_id"))
    tpl = db.get(CommandTemplate, tid) if tid is not None else None
    if tpl is None:
        raise ToolError(f"模板不存在：{args.get('template_id')}")
    if not tpl.enabled:
        raise ToolError("该模板已停用")
    params = args.get("params") if isinstance(args.get("params"), dict) else {}
    try:
        annotated, clean, _cleaned = command_render.render_template(tpl, params)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return {
        "template_name": tpl.name, "vendor": tpl.vendor, "risk_level": tpl.risk_level, "risk_note": tpl.risk_note or "",
        "annotated": annotated, "clean": clean,
    }


def tool_list_topologies(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    rows = db.scalars(select(Topology).order_by(Topology.updated_at.desc(), Topology.id.desc())).all()
    out = []
    for t in rows:
        data = t.data or {}
        out.append({
            "id": t.id, "name": t.name, "description": t.description or "",
            "node_count": len(data.get("nodes") or []), "edge_count": len(data.get("edges") or []),
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        })
    return {"total": len(out), "topologies": out}


def tool_get_topology(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    tid = _to_int(args.get("id"))
    t = db.get(Topology, tid) if tid is not None else None
    if t is None:
        raise ToolError(f"拓扑不存在：{args.get('id')}")
    data = t.data or {}
    nodes = [{
        "id": n.get("id"), "type": n.get("type"), "name": n.get("name"), "vendor": n.get("vendor", ""),
        "model": n.get("model", ""), "mgmt_ip": n.get("mgmt_ip", ""), "link_id": n.get("link_id"),
        "tags": n.get("tags") or [], "notes": n.get("notes", ""), "x": n.get("x"), "y": n.get("y"),
    } for n in (data.get("nodes") or [])[:200]]
    edges = [{
        "id": e.get("id"), "source": e.get("source"), "target": e.get("target"),
        "source_port": e.get("source_port", ""), "target_port": e.get("target_port", ""),
        "bandwidth": e.get("bandwidth", ""), "label": e.get("label", ""), "description": e.get("description", ""),
    } for e in (data.get("edges") or [])[:300]]
    return {"id": t.id, "name": t.name, "description": t.description or "", "nodes": nodes, "edges": edges}


def tool_list_inspection_targets(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    q = str(args.get("query") or "").strip().lower()
    rows = db.scalars(select(InspectionTarget).order_by(InspectionTarget.id)).all()
    out = []
    for t in rows:
        if q and q not in f"{t.name} {t.host} {' '.join(t.tags or [])}".lower():
            continue
        out.append({
            "id": t.id, "name": t.name, "type": t.type, "host": t.host, "port": t.port,
            "tags": t.tags or [], "enabled": t.enabled, "link_id": t.link_id,
        })
    return {"total": len(out), "targets": out}


def tool_list_inspection_runs(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    limit = _to_int(args.get("limit")) or 5
    limit = max(1, min(limit, 20))
    rows = db.scalars(select(InspectionRun).order_by(InspectionRun.id.desc()).limit(limit)).all()
    return {"runs": [{
        "id": r.id, "status": r.status, "trigger_type": r.trigger_type,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "summary": r.summary or {}, "operator_name": r.operator_name or "",
    } for r in rows]}


def tool_get_inspection_report(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    rid = _to_int(args.get("run_id"))
    run = db.get(InspectionRun, rid) if rid is not None else None
    if run is None:
        raise ToolError(f"巡检记录不存在：{args.get('run_id')}")
    rows = db.scalars(select(InspectionResult).where(InspectionResult.run_id == run.id).order_by(InspectionResult.id)).all()
    abnormal = [{
        "target_name": r.target_name, "target_type": r.target_type, "check_label": r.check_label,
        "status": r.status, "message": r.message,
    } for r in rows if r.status != "OK"]
    return {
        "run": {
            "id": run.id, "status": run.status, "trigger_type": run.trigger_type,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "summary": run.summary or {},
        },
        "abnormal_total": len(abnormal),
        "abnormal": abnormal[:60],
    }


# ---------------------------------------------------------------- write handlers (need user confirmation)

def _resolve_link_category(db: Session, name: str) -> int | None:
    name = (name or "").strip()
    if not name or name == "未分类":
        return None
    cat = db.scalar(select(Category).where(Category.scope == "link", Category.name == name).order_by(Category.id))
    if cat is None:
        raise ToolError(f"分类「{name}」不存在，请先创建分类（可用 create_category）")
    return cat.id


def tool_create_link(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    name = str(args.get("name") or "").strip()
    if not name:
        raise ToolError("name 不能为空")
    url = _clean_url(args.get("url"))
    category_id = _resolve_link_category(db, str(args.get("category") or ""))
    max_sort = db.scalar(select(func.max(Link.sort_order)).where(Link.kind == "portal", Link.category_id == category_id))
    link = Link(
        kind="portal", category_id=category_id, name=name[:128], url=url,
        url_internal=_opt_url(args.get("url_internal")), url_external=_opt_url(args.get("url_external")),
        description=str(args.get("description") or "")[:512], tags=_norm_tags(args.get("tags")),
        is_pinned=bool(args.get("is_pinned")), sort_order=(max_sort + 1) if max_sort is not None else 0,
    )
    db.add(link)
    db.flush()
    return {"ok": True, "id": link.id, "name": link.name, "url": link.url}


def tool_update_link(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    lid = _to_int(args.get("id"))
    link = db.get(Link, lid) if lid is not None else None
    if link is None or link.kind != "portal":
        raise ToolError(f"链接不存在：{args.get('id')}")
    changed: list[str] = []
    if args.get("name") is not None:
        name = str(args["name"]).strip()
        if not name:
            raise ToolError("name 不能为空")
        link.name = name[:128]
        changed.append("name")
    if args.get("url") is not None:
        link.url = _clean_url(args["url"])
        changed.append("url")
    if "url_internal" in args:
        link.url_internal = _opt_url(args.get("url_internal"))
        changed.append("url_internal")
    if "url_external" in args:
        link.url_external = _opt_url(args.get("url_external"))
        changed.append("url_external")
    if args.get("description") is not None:
        link.description = str(args.get("description"))[:512]
        changed.append("description")
    if "tags" in args:
        link.tags = _norm_tags(args.get("tags"))
        changed.append("tags")
    if "category" in args and args.get("category") is not None:
        link.category_id = _resolve_link_category(db, str(args.get("category")))
        changed.append("category")
    if args.get("is_pinned") is not None:
        link.is_pinned = bool(args.get("is_pinned"))
        changed.append("is_pinned")
    if not changed:
        raise ToolError("没有提供要修改的字段")
    return {"ok": True, "id": link.id, "name": link.name, "changed": changed}


def tool_delete_link(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    lid = _to_int(args.get("id"))
    link = db.get(Link, lid) if lid is not None else None
    if link is None:
        raise ToolError(f"链接不存在：{args.get('id')}")
    name = link.name
    db.delete(link)
    return {"ok": True, "id": lid, "name": name}


def tool_create_category(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    name = str(args.get("name") or "").strip()[:64]
    if not name:
        raise ToolError("name 不能为空")
    parent_id: int | None = None
    parent_name = str(args.get("parent") or "").strip()
    if parent_name:
        parent = db.scalar(select(Category).where(Category.scope == "link", Category.name == parent_name, Category.parent_id.is_(None)))
        if parent is None:
            raise ToolError(f"父分类「{parent_name}」不存在（父分类需为一级分类）")
        parent_id = parent.id
    if db.scalar(select(Category).where(Category.scope == "link", Category.name == name, Category.parent_id == parent_id)) is not None:
        raise ToolError(f"分类「{name}」已存在")
    max_sort = db.scalar(select(func.max(Category.sort_order)).where(Category.scope == "link", Category.parent_id == parent_id))
    cat = Category(scope="link", name=name, parent_id=parent_id, sort_order=(max_sort + 1) if max_sort is not None else 0)
    db.add(cat)
    db.flush()
    return {"ok": True, "id": cat.id, "name": cat.name, "parent_id": cat.parent_id}


def tool_update_category(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    cid = _to_int(args.get("id"))
    cat = db.get(Category, cid) if cid is not None else None
    if cat is None or cat.scope != "link":
        raise ToolError(f"分类不存在：{args.get('id')}")
    name = str(args.get("name") or "").strip()[:64]
    if not name:
        raise ToolError("name 不能为空")
    cat.name = name
    return {"ok": True, "id": cat.id, "name": cat.name}


def tool_delete_category(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    cid = _to_int(args.get("id"))
    cat = db.get(Category, cid) if cid is not None else None
    if cat is None or cat.scope != "link":
        raise ToolError(f"分类不存在：{args.get('id')}")
    children = db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == cat.id)) or 0
    if children > 0:
        raise ToolError("该分类下还有子分类，请先删除子分类")
    db.execute(sa_update(Link).where(Link.category_id == cat.id).values(category_id=None))
    name = cat.name
    db.delete(cat)
    return {"ok": True, "id": cid, "name": name}


def tool_trigger_inspection(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    stype = str(args.get("scope_type") or "links").strip().lower()
    if stype == "links":
        scope: dict[str, Any] = {"type": "links"}
    elif stype == "all":
        scope = {"type": "all"}
    elif stype == "tag":
        scope = {"type": "tag", "tag": str(args.get("tag") or "").strip()}
    elif stype == "targets":
        scope = {"type": "targets", "ids": args.get("target_ids") or []}
    else:
        raise ToolError("scope_type 只能是 links / all / tag / targets")
    try:
        run = inspection.start_run(
            db, scope, trigger_type="ai", operator_id=ctx.get("user_id"), operator_name=(ctx.get("username") or "AI 助手"),
        )
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return {"ok": True, "run_id": run.id, "total_targets": (run.summary or {}).get("total_targets", 0)}


def tool_save_command_template(db: Session, args: dict[str, Any], ctx: dict[str, Any]) -> Any:
    name = str(args.get("name") or "").strip()[:128]
    if not name:
        raise ToolError("name 不能为空")
    vendor = str(args.get("vendor") or "").strip().lower()
    if vendor not in ("huawei", "h3c", "cisco", "ruijie"):
        raise ToolError("vendor 需为 huawei / h3c / cisco / ruijie")
    body = str(args.get("body") or "")
    params = args.get("params") if isinstance(args.get("params"), list) else []
    clean_body = args.get("clean_body") if isinstance(args.get("clean_body"), str) and args.get("clean_body").strip() else None
    try:
        command_render.validate_template(params, body, clean_body)
    except ValueError as exc:
        raise ToolError(f"模板校验失败：{exc}") from exc
    risk = args.get("risk_level") if args.get("risk_level") in ("low", "medium", "high") else "medium"
    tpl = CommandTemplate(
        slug=f"custom-{uuid4().hex[:8]}", name=name, vendor=vendor,
        platform=str(args.get("platform") or "")[:64], category=str(args.get("category") or "other")[:32],
        keywords=_norm_tags(args.get("keywords")), description=str(args.get("description") or "")[:512],
        params=params, body=body, clean_body=clean_body, risk_level=risk,
        risk_note=str(args.get("risk_note") or "AI 生成，请人工核对")[:512],
        examples=args.get("examples") if isinstance(args.get("examples"), list) else [],
        is_builtin=False, enabled=True, version="1.0", author="AI",
    )
    db.add(tpl)
    db.flush()
    return {"ok": True, "id": tpl.id, "slug": tpl.slug, "name": tpl.name}


# ---------------------------------------------------------------- registry & OpenAI tool schemas

@dataclass
class ToolDef:
    name: str
    description: str
    parameters: dict[str, Any]
    kind: str  # read | write
    handler: Callable[[Session, dict[str, Any], dict[str, Any]], Any]
    risk: str = "low"


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or []}


_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}

TOOLS: dict[str, ToolDef] = {
    "search_links": ToolDef(
        "search_links", "搜索导航台里的平台链接（按名称 / URL / 描述模糊匹配，可按标签、分类过滤）",
        _obj({"query": _STR, "tag": _STR, "category": _STR}), "read", tool_search_links,
    ),
    "get_link": ToolDef("get_link", "查看某个平台链接的详情", _obj({"id": _INT}, ["id"]), "read", tool_get_link),
    "list_tool_links": ToolDef("list_tool_links", "列出工具箱里的自定义外链工具", _obj({"query": _STR}), "read", tool_list_tool_links),
    "list_command_templates": ToolDef(
        "list_command_templates", "搜索 / 列出网络设备命令模板（可按关键词、厂商过滤）",
        _obj({"query": _STR, "vendor": {"type": "string", "enum": ["huawei", "h3c", "cisco", "ruijie"]}}), "read", tool_list_command_templates,
    ),
    "render_command_template": ToolDef(
        "render_command_template", "按模板 ID 和参数渲染配置命令（不落库、不执行）。参数键值需符合模板的 params 定义",
        _obj({"template_id": _INT, "params": {"type": "object"}}, ["template_id"]), "read", tool_render_command_template,
    ),
    "list_topologies": ToolDef("list_topologies", "列出网络拓扑图", _obj({}), "read", tool_list_topologies),
    "get_topology": ToolDef("get_topology", "查看某个拓扑图的节点与连线", _obj({"id": _INT}, ["id"]), "read", tool_get_topology),
    "list_inspection_targets": ToolDef("list_inspection_targets", "列出巡检目标（不含凭据信息）", _obj({"query": _STR}), "read", tool_list_inspection_targets),
    "list_inspection_runs": ToolDef("list_inspection_runs", "查看最近的巡检运行记录", _obj({"limit": _INT}), "read", tool_list_inspection_runs),
    "get_inspection_report": ToolDef(
        "get_inspection_report", "查看某次巡检运行的汇总与异常检查项", _obj({"run_id": _INT}, ["run_id"]), "read", tool_get_inspection_report,
    ),
    "create_link": ToolDef(
        "create_link", "在导航台新增一个平台链接（写操作，需用户确认）",
        _obj({"name": _STR, "url": _STR, "url_internal": _STR, "url_external": _STR, "description": _STR,
              "tags": {"type": "array", "items": _STR}, "category": _STR, "is_pinned": _BOOL}, ["name", "url"]),
        "write", tool_create_link, "low",
    ),
    "update_link": ToolDef(
        "update_link", "修改导航台里的链接（写操作，需用户确认）；只传需要修改的字段",
        _obj({"id": _INT, "name": _STR, "url": _STR, "url_internal": _STR, "url_external": _STR,
              "description": _STR, "tags": {"type": "array", "items": _STR}, "category": _STR, "is_pinned": _BOOL}, ["id"]),
        "write", tool_update_link, "low",
    ),
    "delete_link": ToolDef(
        "delete_link", "删除导航台里的链接（写操作，需用户确认，不可恢复）",
        _obj({"id": _INT}, ["id"]), "write", tool_delete_link, "medium",
    ),
    "create_category": ToolDef(
        "create_category", "新建链接分类（写操作，需用户确认）",
        _obj({"name": _STR, "parent": _STR}, ["name"]), "write", tool_create_category, "low",
    ),
    "update_category": ToolDef(
        "update_category", "重命名链接分类（写操作，需用户确认）",
        _obj({"id": _INT, "name": _STR}, ["id", "name"]), "write", tool_update_category, "low",
    ),
    "delete_category": ToolDef(
        "delete_category", "删除链接分类（写操作，需用户确认；分类下链接会移到未分类）",
        _obj({"id": _INT}, ["id"]), "write", tool_delete_category, "medium",
    ),
    "trigger_inspection": ToolDef(
        "trigger_inspection", "触发一次巡检（写操作，需用户确认）。scope_type=links 巡检导航台全部链接；all 全部启用目标；tag 按标签；targets 指定目标 id 列表",
        _obj({"scope_type": {"type": "string", "enum": ["links", "all", "tag", "targets"]}, "tag": _STR,
              "target_ids": {"type": "array", "items": _INT}}, ["scope_type"]),
        "write", tool_trigger_inspection, "low",
    ),
    "save_command_template": ToolDef(
        "save_command_template", "把一段命令配置保存为自定义命令模板（写操作，需用户确认）。body 为 Jinja2 模板（注释行以 # 开头）",
        _obj({"name": _STR, "vendor": {"type": "string", "enum": ["huawei", "h3c", "cisco", "ruijie"]}, "platform": _STR,
              "category": _STR, "description": _STR, "keywords": {"type": "array", "items": _STR},
              "params": {"type": "array", "items": {"type": "object"}}, "body": _STR, "clean_body": _STR,
              "risk_level": {"type": "string", "enum": ["low", "medium", "high"]}, "risk_note": _STR}, ["name", "vendor", "body"]),
        "write", tool_save_command_template, "low",
    ),
}


def openai_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in TOOLS.values()
    ]


def describe_action(db: Session, name: str, args: dict[str, Any]) -> str:
    """生成给用户确认卡片看的中文摘要（由后端生成，不信任模型输出）。"""
    try:
        if name == "create_link":
            cat = f"，分类「{args.get('category')}」" if args.get("category") else ""
            return f"新增链接「{args.get('name')}」→ {args.get('url')}{cat}"
        if name == "update_link":
            lid = _to_int(args.get("id"))
            link = db.get(Link, lid) if lid is not None else None
            target = f"「{link.name}」" if link else f"#{args.get('id')}"
            keys = [k for k in ("name", "url", "url_internal", "url_external", "description", "tags", "category", "is_pinned") if args.get(k) is not None]
            return f"修改链接{target}（字段：{', '.join(keys) or '无'}）"
        if name == "delete_link":
            lid = _to_int(args.get("id"))
            link = db.get(Link, lid) if lid is not None else None
            return f"删除链接「{link.name if link else '#' + str(args.get('id'))}」（不可恢复）"
        if name == "create_category":
            return f"新建分类「{args.get('name')}」" + (f"（父分类：{args.get('parent')}）" if args.get("parent") else "")
        if name == "update_category":
            return f"重命名分类 #{args.get('id')} → 「{args.get('name')}」"
        if name == "delete_category":
            return f"删除分类 #{args.get('id')}（其中链接将移到未分类）"
        if name == "trigger_inspection":
            st = args.get("scope_type")
            label = {"links": "导航台全部链接", "all": "全部启用目标", "tag": f"标签 {args.get('tag')}", "targets": f"{len(args.get('target_ids') or [])} 个指定目标"}.get(str(st), str(st))
            return f"触发巡检（范围：{label}）"
        if name == "save_command_template":
            return f"保存命令模板「{args.get('name')}」（{args.get('vendor')}）"
    except Exception:  # noqa: BLE001
        pass
    return f"执行 {name}"
