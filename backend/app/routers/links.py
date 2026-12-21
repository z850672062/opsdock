from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select, update as sa_update
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..config import get_settings
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import Category, Link, User, utcnow
from ..schemas import (
    BookmarkImportOut,
    BookmarkPreviewOut,
    CategoryIn,
    CategoryOut,
    CategoryUpdate,
    ImportJsonIn,
    ImportResultOut,
    LinkIn,
    LinkOut,
    LinkUpdate,
    ReorderIn,
)
from ..services import link_ops
from ..services.bookmarks import parse_bookmarks_html

router = APIRouter(tags=["links"], dependencies=[Depends(get_current_user)])

ICON_CTYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/svg+xml": ".svg",
    "image/x-icon": ".ico",
    "image/vnd.microsoft.icon": ".ico",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
ICON_NAME_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|svg|ico|webp|gif)$")
MAX_ICON_BYTES = 512 * 1024
MAX_BOOKMARK_BYTES = 5 * 1024 * 1024


# ---------------------------------------------------------------- categories

@router.get("/categories", response_model=list[CategoryOut])
def list_categories(scope: str | None = None, db: Session = Depends(get_db)) -> list[Category]:
    stmt = select(Category).order_by(Category.scope, Category.sort_order, Category.id)
    if scope:
        stmt = stmt.where(Category.scope == scope)
    return list(db.scalars(stmt).all())


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(
    payload: CategoryIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Category:
    name = payload.name.strip()
    if not name:
        api_error(400, "INVALID_NAME", "分类名称不能为空")
    if payload.parent_id is not None:
        parent = db.get(Category, payload.parent_id)
        if parent is None or parent.scope != payload.scope:
            api_error(400, "INVALID_PARENT", "父分类不存在或类型不一致")
        if parent.parent_id is not None:
            api_error(400, "MAX_DEPTH", "分类最多支持两级")
    max_sort = db.scalar(
        select(func.max(Category.sort_order)).where(
            Category.scope == payload.scope, Category.parent_id == payload.parent_id
        )
    )
    sort_order = payload.sort_order if payload.sort_order is not None else ((max_sort + 1) if max_sort is not None else 0)
    cat = Category(scope=payload.scope, name=name[:64], parent_id=payload.parent_id, sort_order=sort_order)
    db.add(cat)
    db.flush()
    log_audit(
        db, user=user, action="category.create", resource_type="category", resource_id=cat.id,
        summary=f"新建分类「{cat.name}」",
    )
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Category:
    cat = db.get(Category, category_id)
    if cat is None:
        api_error(404, "CATEGORY_NOT_FOUND", "分类不存在")
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is not None:
        fields["name"] = fields["name"].strip()[:64]
        if not fields["name"]:
            api_error(400, "INVALID_NAME", "分类名称不能为空")
    if "parent_id" in fields and fields["parent_id"] is not None:
        parent = db.get(Category, fields["parent_id"])
        if parent is None or parent.scope != cat.scope:
            api_error(400, "INVALID_PARENT", "父分类不存在或类型不一致")
        if parent.id == cat.id:
            api_error(400, "INVALID_PARENT", "不能将分类设为自己的子分类")
        if parent.parent_id is not None:
            api_error(400, "MAX_DEPTH", "分类最多支持两级")
        child_count = db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == cat.id)) or 0
        if child_count > 0:
            api_error(400, "HAS_CHILDREN", "该分类下还有子分类，不能再移入其他分类")
    for key, value in fields.items():
        setattr(cat, key, value)
    log_audit(
        db, user=user, action="category.update", resource_type="category", resource_id=cat.id,
        summary=f"修改分类「{cat.name}」", detail={k: str(v) for k, v in fields.items()},
    )
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    cat = db.get(Category, category_id)
    if cat is None:
        api_error(404, "CATEGORY_NOT_FOUND", "分类不存在")
    child_count = db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == cat.id)) or 0
    if child_count > 0:
        api_error(400, "HAS_CHILDREN", "请先删除或移动子分类")
    db.execute(sa_update(Link).where(Link.category_id == cat.id).values(category_id=None))
    name = cat.name
    db.delete(cat)
    log_audit(db, user=user, action="category.delete", resource_type="category", resource_id=category_id, summary=f"删除分类「{name}」")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- links: static routes first

@router.get("/links", response_model=list[LinkOut])
def list_links(
    kind: str | None = None,
    category_id: int | None = None,
    q: str | None = None,
    tag: str | None = None,
    pinned: bool | None = None,
    db: Session = Depends(get_db),
) -> list[Link]:
    stmt = select(Link)
    if kind:
        stmt = stmt.where(Link.kind == kind)
    if category_id is not None:
        stmt = stmt.where(Link.category_id == category_id)
    if pinned is not None:
        stmt = stmt.where(Link.is_pinned == pinned)
    links = list(db.scalars(stmt).all())
    if tag:
        links = [l for l in links if tag in (l.tags or [])]
    if q and q.strip():
        needle = q.strip().lower()

        def matches(link: Link) -> bool:
            haystack = " ".join(
                [link.name or "", link.url or "", link.url_internal or "", link.url_external or "",
                 link.description or "", " ".join(link.tags or [])]
            ).lower()
            return needle in haystack

        links = [l for l in links if matches(l)]
    links.sort(key=lambda l: (not l.is_pinned, l.sort_order, l.id))
    return links


@router.get("/links/export")
def export_links(db: Session = Depends(get_db)) -> JSONResponse:
    payload = link_ops.export_payload(db)
    filename = "opsdock-links-" + utcnow().strftime("%Y%m%d-%H%M%S") + ".json"
    return JSONResponse(content=payload, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/links/import/json", response_model=ImportResultOut)
def import_links_json(
    payload: ImportJsonIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ImportResultOut:
    try:
        result = link_ops.import_payload(db, payload.data, payload.mode)
    except ValueError as exc:
        api_error(400, "IMPORT_FAILED", str(exc))
    log_audit(
        db, user=user, action="links.import", resource_type="link",
        summary=f"导入 JSON（{payload.mode}）：新增 {result.links_created}，跳过 {result.links_skipped}",
    )
    db.commit()
    return result


@router.post("/links/import/bookmarks/preview", response_model=BookmarkPreviewOut)
async def preview_bookmarks(file: UploadFile = File(...), db: Session = Depends(get_db)) -> BookmarkPreviewOut:
    raw = await file.read()
    if len(raw) > MAX_BOOKMARK_BYTES:
        api_error(400, "FILE_TOO_LARGE", "书签文件不能超过 5MB")
    bookmarks = parse_bookmarks_html(raw.decode("utf-8", errors="ignore"))
    items = link_ops.preview_bookmarks(db, bookmarks)
    return BookmarkPreviewOut(items=items, total=len(items), skipped=0)


@router.post("/links/import/bookmarks", response_model=BookmarkImportOut)
async def import_bookmarks(
    file: UploadFile = File(...),
    selected: str = Form("all"),
    mode: str = Form("folders"),
    category_id: int | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> BookmarkImportOut:
    raw = await file.read()
    if len(raw) > MAX_BOOKMARK_BYTES:
        api_error(400, "FILE_TOO_LARGE", "书签文件不能超过 5MB")
    bookmarks = parse_bookmarks_html(raw.decode("utf-8", errors="ignore"))
    if selected.strip() == "all":
        indexes = list(range(len(bookmarks)))
    else:
        indexes = [int(x) for x in selected.split(",") if x.strip().isdigit()]
    chosen = [bookmarks[i] for i in indexes if 0 <= i < len(bookmarks)]
    result = link_ops.import_bookmarks(
        db, chosen, folder_mode=(mode == "folders"), category_id=category_id if mode == "category" else None
    )
    log_audit(
        db, user=user, action="links.import", resource_type="link",
        summary=f"导入书签：新增 {result.links_created}，跳过 {result.links_skipped}，新建分类 {result.categories_created}",
    )
    db.commit()
    return result


@router.post("/links/reorder")
def reorder_links(payload: ReorderIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    updated = 0
    for item in payload.items:
        link = db.get(Link, item.id)
        if link is None:
            continue
        link.sort_order = item.sort_order
        if "category_id" in item.model_fields_set:
            link.category_id = item.category_id
        updated += 1
    log_audit(db, user=user, action="links.reorder", resource_type="link", summary=f"调整链接顺序（{updated} 条）")
    db.commit()
    return {"ok": True, "updated": updated}


@router.post("/links/upload-icon")
async def upload_icon(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    ctype = (file.content_type or "").lower().split(";")[0].strip()
    ext = ICON_CTYPES.get(ctype)
    if not ext:
        api_error(400, "INVALID_FILE_TYPE", "仅支持 PNG / JPG / SVG / ICO / WEBP / GIF 图标")
    data = await file.read()
    if not data or len(data) > MAX_ICON_BYTES:
        api_error(400, "FILE_TOO_LARGE", "图标文件不能为空且不超过 512KB")
    name = f"{uuid4().hex}{ext}"
    path = get_settings().data_path / "uploads" / "icons" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    log_audit(db, user=user, action="link.icon_upload", resource_type="link", summary=f"上传图标 {name}")
    db.commit()
    return {"url": f"/api/v1/uploads/icons/{name}"}


FAVICON_MISS_TTL = 24 * 3600


@router.get("/links/favicon")
def get_favicon(url: str, _: User = Depends(get_current_user)) -> Response:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        api_error(400, "INVALID_URL", "无效的 URL")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    cache_dir = get_settings().data_path / "cache" / "favicon"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(origin.encode("utf-8")).hexdigest()
    data_file = cache_dir / key
    ct_file = cache_dir / f"{key}.ct"
    miss_file = cache_dir / f"{key}.missing"
    if not data_file.exists():
        # 负面缓存：24 小时内取不到图标的源直接返回 204（不重复请求，也不在浏览器控制台刷 404）
        if miss_file.exists():
            try:
                if time.time() - miss_file.stat().st_mtime < FAVICON_MISS_TTL:
                    return Response(status_code=204)
                miss_file.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            import httpx

            headers = {"User-Agent": "Mozilla/5.0 (compatible; OpsDock/1.0)"}
            with httpx.Client(timeout=3.5, follow_redirects=True, headers=headers) as client:
                resp = client.get(origin + "/favicon.ico")
                if resp.status_code >= 400 or not resp.content or len(resp.content) > 300_000:
                    raise ValueError("no favicon")
                ctype = (resp.headers.get("content-type", "").split(";")[0].strip() or "image/x-icon").lower()
                if not ctype.startswith("image/"):
                    ctype = "image/x-icon"
                data_file.write_bytes(resp.content)
                ct_file.write_text(ctype, encoding="utf-8")
            if miss_file.exists():
                miss_file.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            try:
                miss_file.write_text(str(int(time.time())), encoding="utf-8")
            except OSError:
                pass
            return Response(status_code=204)
    ctype = ct_file.read_text(encoding="utf-8").strip() if ct_file.exists() else "image/x-icon"
    return Response(content=data_file.read_bytes(), media_type=ctype, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/uploads/icons/{name}")
def get_uploaded_icon(name: str, _: User = Depends(get_current_user)) -> FileResponse:
    if not ICON_NAME_RE.match(name):
        api_error(404, "NOT_FOUND", "图标不存在")
    path: Path = get_settings().data_path / "uploads" / "icons" / name
    if not path.is_file():
        api_error(404, "NOT_FOUND", "图标不存在")
    return FileResponse(str(path), headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- links: create & dynamic routes

@router.post("/links", response_model=LinkOut, status_code=201)
def create_link(payload: LinkIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Link:
    if payload.category_id is not None:
        cat = db.get(Category, payload.category_id)
        expected_scope = "link" if payload.kind == "portal" else "tool"
        if cat is None or cat.scope != expected_scope:
            api_error(400, "INVALID_CATEGORY", "分类不存在或与链接类型不匹配")
    sort_order = payload.sort_order
    if sort_order is None:
        max_sort = db.scalar(
            select(func.max(Link.sort_order)).where(Link.kind == payload.kind, Link.category_id == payload.category_id)
        )
        sort_order = (max_sort + 1) if max_sort is not None else 0
    link = Link(
        kind=payload.kind,
        category_id=payload.category_id,
        name=payload.name.strip(),
        url=payload.url,
        url_internal=payload.url_internal,
        url_external=payload.url_external,
        description=payload.description.strip(),
        tags=payload.tags,
        icon_type=payload.icon_type,
        icon_url=payload.icon_url,
        is_pinned=payload.is_pinned,
        sort_order=sort_order,
    )
    db.add(link)
    db.flush()
    log_audit(
        db, user=user, action="link.create", resource_type="link", resource_id=link.id,
        summary=f"新增{'工具' if link.kind == 'tool' else '链接'}「{link.name}」→ {link.url}",
    )
    db.commit()
    db.refresh(link)
    return link


@router.get("/links/{link_id}", response_model=LinkOut)
def get_link(link_id: int, db: Session = Depends(get_db)) -> Link:
    link = db.get(Link, link_id)
    if link is None:
        api_error(404, "LINK_NOT_FOUND", "链接不存在")
    return link  # type: ignore[return-value]


@router.patch("/links/{link_id}", response_model=LinkOut)
def update_link(
    link_id: int, payload: LinkUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Link:
    link = db.get(Link, link_id)
    if link is None:
        api_error(404, "LINK_NOT_FOUND", "链接不存在")
    fields = payload.model_dump(exclude_unset=True)
    for required_field in ("name", "url", "icon_type", "is_pinned", "sort_order"):
        if required_field in fields and fields[required_field] is None:
            fields.pop(required_field)
    if "description" in fields and fields["description"] is None:
        fields["description"] = ""
    if "name" in fields:
        fields["name"] = fields["name"].strip()
    if fields.get("category_id") is not None:
        cat = db.get(Category, fields["category_id"])
        expected_scope = "link" if link.kind == "portal" else "tool"
        if cat is None or cat.scope != expected_scope:
            api_error(400, "INVALID_CATEGORY", "分类不存在或与链接类型不匹配")
    for key, value in fields.items():
        setattr(link, key, value)
    log_audit(
        db, user=user, action="link.update", resource_type="link", resource_id=link.id,
        summary=f"修改链接「{link.name}」", detail={k: str(v) for k, v in fields.items()},
    )
    db.commit()
    db.refresh(link)
    return link


@router.delete("/links/{link_id}")
def delete_link(link_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    link = db.get(Link, link_id)
    if link is None:
        api_error(404, "LINK_NOT_FOUND", "链接不存在")
    name = link.name
    db.delete(link)
    log_audit(db, user=user, action="link.delete", resource_type="link", resource_id=link_id, summary=f"删除链接「{name}」")
    db.commit()
    return {"ok": True}


@router.post("/links/{link_id}/click")
def click_link(link_id: int, db: Session = Depends(get_db)) -> dict:
    link = db.get(Link, link_id)
    if link is None:
        api_error(404, "LINK_NOT_FOUND", "链接不存在")
    link.click_count = (link.click_count or 0) + 1
    link.last_accessed_at = utcnow()
    db.commit()
    return {"ok": True}
