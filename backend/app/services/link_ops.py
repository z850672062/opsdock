from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import Category, Link
from ..schemas import BookmarkImportOut, ImportResultOut
from .bookmarks import Bookmark

KINDS = ("portal", "tool")


def _norm_url(u: str | None) -> str:
    return (u or "").strip().lower()


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _clean_tags(tags: Any) -> list[str]:
    if not isinstance(tags, list):
        return []
    out: list[str] = []
    for t in tags:
        t = str(t).strip()[:24]
        if t and t not in out:
            out.append(t)
    return out[:10]


def _opt_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip()
    if v.lower().startswith(("http://", "https://")) and len(v) <= 2048:
        return v
    return None


def export_payload(db: Session) -> dict[str, Any]:
    cats = db.scalars(select(Category).order_by(Category.scope, Category.sort_order, Category.id)).all()
    links = db.scalars(select(Link).order_by(Link.kind, Link.sort_order, Link.id)).all()
    return {
        "app": "OpsDock",
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "categories": [
            {
                "id": c.id,
                "scope": c.scope,
                "name": c.name,
                "parent_id": c.parent_id,
                "sort_order": c.sort_order,
            }
            for c in cats
        ],
        "links": [
            {
                "kind": l.kind,
                "category_id": l.category_id,
                "name": l.name,
                "url": l.url,
                "url_internal": l.url_internal,
                "url_external": l.url_external,
                "description": l.description,
                "tags": l.tags or [],
                "icon_type": l.icon_type,
                "icon_url": l.icon_url,
                "is_pinned": l.is_pinned,
                "sort_order": l.sort_order,
            }
            for l in links
        ],
    }


def import_payload(db: Session, data: dict[str, Any], mode: str = "merge") -> ImportResultOut:
    cats_in = data.get("categories") or []
    links_in = data.get("links") or []
    if not isinstance(cats_in, list) or not isinstance(links_in, list):
        raise ValueError("导入文件格式不正确：categories / links 应为数组")

    if mode == "replace":
        db.execute(delete(Link))
        db.execute(delete(Category))
        db.flush()

    existing_cats = db.scalars(select(Category)).all()
    cat_keys: dict[tuple[str, str, int | None], int] = {
        (c.scope, c.name, c.parent_id): c.id for c in existing_cats
    }
    id_map: dict[int, int] = {}
    created_cats = 0

    def ensure_cat(raw: dict[str, Any], parent_id: int | None) -> int | None:
        nonlocal created_cats
        scope = raw.get("scope") if raw.get("scope") in ("link", "tool") else "link"
        name = str(raw.get("name") or "").strip()[:64]
        if not name:
            return None
        key = (scope, name, parent_id)
        if key not in cat_keys:
            cat = Category(scope=scope, name=name, parent_id=parent_id, sort_order=_to_int(raw.get("sort_order")) or 0)
            db.add(cat)
            db.flush()
            cat_keys[key] = cat.id
            created_cats += 1
        new_id = cat_keys[key]
        old_id = _to_int(raw.get("id"))
        if old_id is not None:
            id_map[old_id] = new_id
        return new_id

    pending = [c for c in cats_in if isinstance(c, dict)]
    while pending:
        rest: list[dict[str, Any]] = []
        progressed = False
        for raw in pending:
            op = raw.get("parent_id")
            op_int = _to_int(op) if op is not None else None
            if op is not None and op_int is not None and op_int not in id_map:
                rest.append(raw)
                continue
            if ensure_cat(raw, id_map.get(op_int) if op_int is not None else None) is not None:
                progressed = True
        pending = rest
        if not progressed:
            break
    for raw in pending:  # orphan / cyclic parents -> import as root categories
        ensure_cat(raw, None)

    existing_keys: set[tuple[str, str]] = {(l.kind, _norm_url(l.url)) for l in db.scalars(select(Link)).all()}
    created_links = 0
    skipped = 0
    for raw in links_in:
        if not isinstance(raw, dict):
            continue
        kind = raw.get("kind") if raw.get("kind") in KINDS else "portal"
        url = str(raw.get("url") or "").strip()
        name = str(raw.get("name") or "").strip()[:128]
        if not name or not url.lower().startswith(("http://", "https://")) or len(url) > 2048:
            skipped += 1
            continue
        key = (kind, _norm_url(url))
        if mode == "merge" and key in existing_keys:
            skipped += 1
            continue
        old_cat = _to_int(raw.get("category_id"))
        link = Link(
            kind=kind,
            category_id=id_map.get(old_cat) if old_cat is not None else None,
            name=name,
            url=url,
            url_internal=_opt_url(raw.get("url_internal")),
            url_external=_opt_url(raw.get("url_external")),
            description=str(raw.get("description") or "")[:512],
            tags=_clean_tags(raw.get("tags")),
            icon_type=raw.get("icon_type") if raw.get("icon_type") in ("auto", "custom", "none") else "auto",
            icon_url=str(raw.get("icon_url") or "") or None,
            is_pinned=bool(raw.get("is_pinned")),
            sort_order=_to_int(raw.get("sort_order")) or 0,
        )
        db.add(link)
        db.flush()
        existing_keys.add(key)
        created_links += 1

    return ImportResultOut(categories_created=created_cats, links_created=created_links, links_skipped=skipped)


def preview_bookmarks(db: Session, bookmarks: list[Bookmark]) -> list[dict[str, Any]]:
    existing = {_norm_url(u) for u in db.scalars(select(Link.url).where(Link.kind == "portal")).all()}
    return [
        {
            "index": i,
            "title": bm.title,
            "url": bm.url,
            "folder": bm.folder,
            "exists": _norm_url(bm.url) in existing,
        }
        for i, bm in enumerate(bookmarks)
    ]


def import_bookmarks(
    db: Session,
    bookmarks: list[Bookmark],
    folder_mode: bool = True,
    category_id: int | None = None,
) -> BookmarkImportOut:
    existing = {_norm_url(u) for u in db.scalars(select(Link.url).where(Link.kind == "portal")).all()}
    if category_id is not None:
        cat = db.get(Category, category_id)
        if cat is None or cat.scope != "link":
            category_id = None

    max_cat_sort = db.scalar(
        select(func.max(Category.sort_order)).where(Category.scope == "link", Category.parent_id.is_(None))
    )
    next_cat_sort = (max_cat_sort + 1) if max_cat_sort is not None else 0
    max_link_sort = db.scalar(select(func.max(Link.sort_order)).where(Link.kind == "portal"))
    next_link_sort = (max_link_sort + 1) if max_link_sort is not None else 0

    cat_cache: dict[str, int] = {}
    created_cats = 0
    created_links = 0
    skipped = 0

    for bm in bookmarks:
        url = (bm.url or "").strip()
        if not url.lower().startswith(("http://", "https://")) or len(url) > 2048:
            skipped += 1
            continue
        if _norm_url(url) in existing:
            skipped += 1
            continue
        target_cat = category_id
        if folder_mode:
            folder = (bm.folder or "").strip()[:64]
            if folder:
                if folder not in cat_cache:
                    cat = db.scalar(
                        select(Category).where(
                            Category.scope == "link", Category.name == folder, Category.parent_id.is_(None)
                        )
                    )
                    if cat is None:
                        cat = Category(scope="link", name=folder, parent_id=None, sort_order=next_cat_sort)
                        next_cat_sort += 1
                        db.add(cat)
                        db.flush()
                        created_cats += 1
                    cat_cache[folder] = cat.id
                target_cat = cat_cache[folder]
        link = Link(
            kind="portal",
            category_id=target_cat,
            name=(bm.title or url)[:128],
            url=url,
            sort_order=next_link_sort,
        )
        next_link_sort += 1
        db.add(link)
        db.flush()
        existing.add(_norm_url(url))
        created_links += 1

    return BookmarkImportOut(categories_created=created_cats, links_created=created_links, links_skipped=skipped)
