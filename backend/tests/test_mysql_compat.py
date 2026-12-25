import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from app.database import Base
from app.models import Category, Link, User
from app.services.db_migrate import migrate_database


def test_mysql_dialect_ddl_and_queries_compile():
    dialect = mysql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "CREATE TABLE" in ddl
    for stmt in (select(Link), select(User).where(User.is_active.is_(True))):
        sql = str(stmt.compile(dialect=dialect))
        assert "SELECT" in sql


def test_migrate_sqlite_to_sqlite_copy(tmp_path):
    src = create_engine(f"sqlite:///{(tmp_path / 'src.db').as_posix()}")
    Base.metadata.create_all(src)
    with Session(src) as s:
        s.add(User(username="admin", password_hash="x"))
        cat = Category(scope="link", name="监控")
        s.add(cat)
        s.flush()
        s.add(Link(kind="portal", category_id=cat.id, name="Zabbix", url="http://10.0.0.1/", tags=["监控"], sort_order=1))
        s.commit()

    tgt = create_engine(f"sqlite:///{(tmp_path / 'tgt.db').as_posix()}")
    counts = migrate_database(src, tgt)
    assert counts["users"] == 1 and counts["categories"] == 1 and counts["links"] == 1
    with Session(tgt) as s:
        link = s.scalar(select(Link))
        assert link is not None and link.name == "Zabbix" and link.tags == ["监控"]

    with pytest.raises(RuntimeError):
        migrate_database(src, tgt)
    counts2 = migrate_database(src, tgt, replace=True)
    assert counts2["links"] == 1


def test_ensure_schema_adds_missing_nullable_columns(tmp_path):
    from sqlalchemy import inspect, text

    from app.database import ensure_schema

    eng = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with eng.begin() as conn:
        conn.execute(text(
            "CREATE TABLE ai_messages (id INTEGER PRIMARY KEY, conversation_id INTEGER, role VARCHAR(16), "
            "content TEXT, tool_calls JSON, tool_call_id VARCHAR(80), created_at DATETIME)"
        ))
        conn.execute(text(
            "INSERT INTO ai_messages (conversation_id, role, content, created_at) "
            "VALUES (1, 'user', 'hi', '2026-01-01 00:00:00')"
        ))
    added = ensure_schema(eng)
    assert "ai_messages.refs" in added and "ai_messages.usage" in added
    cols = {c["name"] for c in inspect(eng).get_columns("ai_messages")}
    assert {"refs", "usage"} <= cols
    assert ensure_schema(eng) == []
