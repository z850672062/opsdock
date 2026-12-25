from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import ensure_dirs, get_settings, resolved_database_url


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        s = get_settings()
        ensure_dirs(s)
        url = resolved_database_url(s)
        if url.startswith("sqlite"):
            _engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
        else:
            # MySQL / PostgreSQL：连接池自动检测断线 & 定期回收
            _engine = create_engine(url, pool_pre_ping=True, pool_recycle=1800, future=True)
        if url.startswith("sqlite"):

            @event.listens_for(_engine, "connect")
            def _set_sqlite_pragma(dbapi_conn, _record):  # pragma: no cover - trivial
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA busy_timeout=8000")
                cur.close()

    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from . import models  # noqa: F401  (ensure models are imported)

    Base.metadata.create_all(bind=get_engine())


def ensure_schema(engine: Engine | None = None) -> list[str]:
    """轻量自动迁移：给已存在的表补齐模型中新增的可空列（SQLite / MySQL / PostgreSQL 通用）。"""
    from sqlalchemy import inspect, text
    from sqlalchemy.schema import CreateColumn

    from . import models  # noqa: F401

    eng = engine or get_engine()
    insp = inspect(eng)
    existing_tables = set(insp.get_table_names())
    prep = eng.dialect.identifier_preparer
    added: list[str] = []
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or not col.nullable:
                    continue
                col_ddl = str(CreateColumn(col).compile(dialect=eng.dialect))
                conn.execute(text(f"ALTER TABLE {prep.quote(table.name)} ADD COLUMN {col_ddl}"))
                added.append(f"{table.name}.{col.name}")
    return added


def reset_engine_for_tests() -> None:  # pragma: no cover - test helper
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
