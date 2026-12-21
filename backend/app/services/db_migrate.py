from __future__ import annotations

from typing import Any

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine

from .. import models  # noqa: F401  (确保所有表已注册到 metadata)
from ..database import Base


def _existing_tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def migrate_database(src: Engine, tgt: Engine, *, replace: bool = False) -> dict[str, int]:
    """把 src（SQLite）中的全部表数据复制到 tgt（MySQL / PostgreSQL / 另一个 SQLite）。

    - 自动在目标库建表（create_all）
    - 目标库已有数据时默认抛 RuntimeError；replace=True 时先清空目标表再导入
    - 返回 {表名: 复制的行数}
    """
    Base.metadata.create_all(bind=tgt)
    src_tables = _existing_tables(src)
    tables = [t for t in Base.metadata.sorted_tables if t.name in src_tables]
    tgt_url = tgt.url.render_as_string(hide_password=False)
    is_mysql = tgt_url.startswith("mysql")
    is_pg = tgt_url.startswith("postgresql")

    counts: dict[str, int] = {}
    with tgt.begin() as tc:
        if is_mysql:
            tc.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        has_rows = False
        for t in tables:
            if tc.execute(select(t).limit(1)).first() is not None:
                has_rows = True
                break
        if has_rows and not replace:
            if is_mysql:
                tc.execute(text("SET FOREIGN_KEY_CHECKS=1"))
            raise RuntimeError("目标数据库已有数据，已中止（如需覆盖请使用 --replace）")
        if has_rows and replace:
            for t in reversed(tables):
                tc.execute(t.delete())

        with src.connect() as sc:
            for t in tables:
                rows: list[dict[str, Any]] = [dict(r) for r in sc.execute(select(t)).mappings().all()]
                if rows:
                    tc.execute(t.insert(), rows)
                counts[t.name] = len(rows)

        if is_mysql:
            tc.execute(text("SET FOREIGN_KEY_CHECKS=1"))
        if is_pg:
            for t in tables:
                if "id" in t.c:
                    try:
                        tc.execute(text(
                            f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), COALESCE((SELECT MAX(id) FROM {t.name}), 1))"
                        ))
                    except Exception:  # noqa: BLE001
                        pass
    return counts
