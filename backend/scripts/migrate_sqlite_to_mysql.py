#!/usr/bin/env python3
"""把 SQLite 数据库（默认 /data/opsdock.db）的数据迁移到当前 DATABASE_URL 指向的 MySQL / PostgreSQL。

用法（容器内执行，例如）：
    python /app/backend/scripts/migrate_sqlite_to_mysql.py /data/opsdock.db
    python /app/backend/scripts/migrate_sqlite_to_mysql.py /data/opsdock.db --replace

要求：环境变量 DATABASE_URL 已指向目标数据库（非 SQLite），且目标库为空（或加 --replace 覆盖）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402

from app.config import get_settings, resolved_database_url  # noqa: E402
from app.database import get_engine  # noqa: E402
from app.services.db_migrate import migrate_database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="把 SQLite 数据迁移到 DATABASE_URL 指向的数据库（MySQL / PostgreSQL）")
    parser.add_argument("sqlite_path", nargs="?", default=None, help="SQLite 文件路径，默认 <data_dir>/opsdock.db")
    parser.add_argument("--replace", action="store_true", help="目标库已有数据时先清空再导入")
    args = parser.parse_args()

    settings = get_settings()
    target_url = resolved_database_url(settings)
    if target_url.startswith("sqlite"):
        print("错误：当前 DATABASE_URL 仍指向 SQLite。请先配置 MySQL 的 DATABASE_URL 再运行。")
        return 2
    src_path = Path(args.sqlite_path) if args.sqlite_path else (settings.data_path / "opsdock.db")
    if not src_path.is_file():
        print(f"错误：找不到 SQLite 文件 {src_path}")
        return 2

    src_engine = create_engine(f"sqlite:///{src_path.as_posix()}")
    tgt_engine = get_engine()
    print(f"源：{src_path}")
    print(f"目标：{tgt_engine.url.render_as_string(hide_password=True)}")
    try:
        counts = migrate_database(src_engine, tgt_engine, replace=args.replace)
    except RuntimeError as exc:
        print(f"错误：{exc}")
        return 2
    total = 0
    for name, n in counts.items():
        print(f"  {name}: {n}")
        total += n
    print(f"迁移完成，共 {total} 行。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
