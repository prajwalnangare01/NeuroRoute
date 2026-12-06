"""SQLAlchemy engine and session management supporting Supabase PostgreSQL + local dev fallback."""

from typing import Generator, Optional, Tuple

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for NeuroRoute ORM models."""


_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None


def build_engine(database_url: Optional[str] = None) -> Engine:
    url = (database_url or get_settings().effective_database_url).strip()
    connect_args = {}
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    else:
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10
    return create_engine(url, connect_args=connect_args, **kwargs)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def SessionLocal() -> Session:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionLocal()


def reset_engine(database_url: Optional[str] = None) -> None:
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(database_url) if database_url else None
    _SessionLocal = None


def _ensure_additive_columns(engine) -> None:
    """Safely add new schema columns on pre-existing SQLite/PostgreSQL tables without dropping data."""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    migrations = {
        "chat_messages": [
            ("user_feedback", "INTEGER"),
        ],
        "model_specs": [
            ("total_runs", "INTEGER NOT NULL DEFAULT 0"),
            ("escalation_count", "INTEGER NOT NULL DEFAULT 0"),
            ("positive_feedback_count", "INTEGER NOT NULL DEFAULT 0"),
            ("negative_feedback_count", "INTEGER NOT NULL DEFAULT 0"),
            ("adaptive_score_offset", "FLOAT NOT NULL DEFAULT 0.0"),
            ("context_window", "INTEGER NOT NULL DEFAULT 32768"),
        ],
        "scoring_policies": [
            ("max_budget_per_query_usd", "FLOAT NOT NULL DEFAULT 0.02"),
            ("approval_mode", "VARCHAR(40) NOT NULL DEFAULT 'auto'"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            if table not in table_names:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table)}
            for col_name, col_ddl in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))


def init_db() -> None:
    from app.database import models  # noqa: F401

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    _ensure_additive_columns(engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> Tuple[bool, Optional[str]]:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        return False, str(exc.__class__.__name__)
    except Exception as exc:
        return False, str(exc.__class__.__name__)
