from __future__ import annotations

import html
import re
from dataclasses import dataclass

TOKEN_RE = re.compile(
    r"<H3[^>]*>(.*?)</H3>|<A\b([^>]*)>(.*?)</A>|<DL[^>]*>|</DL>",
    re.IGNORECASE | re.DOTALL,
)
HREF_RE = re.compile(r"href\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)

ROOT_FOLDER_NAMES = {
    "bookmarks bar",
    "bookmarks toolbar",
    "bookmarks",
    "bookmarks menu",
    "other bookmarks",
    "书签栏",
    "书签工具栏",
    "书签菜单",
    "其他书签",
}


@dataclass
class Bookmark:
    title: str
    url: str
    folder: str


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def parse_bookmarks_html(content: str) -> list[Bookmark]:
    """Parse a Netscape bookmark HTML export (Chrome / Edge / Firefox)."""
    bookmarks: list[Bookmark] = []
    stack: list[str | None] = []
    pending_folder: str | None = None
    seen: set[str] = set()

    for match in TOKEN_RE.finditer(content or ""):
        token = match.group(0)
        upper = token[:3].upper()
        if upper == "<H3":
            name = html.unescape(_strip_tags(match.group(1) or "")).strip() or None
            pending_folder = name
        elif token.upper().startswith("<DL"):
            stack.append(pending_folder)
            pending_folder = None
        elif token.upper().startswith("</DL"):
            if stack:
                stack.pop()
        else:  # <A ...>...</A>
            attrs = match.group(2) or ""
            title = html.unescape(_strip_tags(match.group(3) or "")).strip()
            href_match = HREF_RE.search(attrs)
            if not href_match:
                continue
            href = html.unescape(href_match.group(1) or href_match.group(2) or href_match.group(3) or "").strip()
            if not href.lower().startswith(("http://", "https://")):
                continue
            if href in seen:
                continue
            seen.add(href)
            folders = [f for f in stack if f and f.strip().lower() not in ROOT_FOLDER_NAMES]
            folder = folders[-1] if folders else ""
            bookmarks.append(Bookmark(title=title or href, url=href, folder=folder))

    return bookmarks
