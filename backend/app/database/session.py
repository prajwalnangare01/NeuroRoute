"""Supabase PostgreSQL engine, session management, and health checks."""

from typing import Generator, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for all NeuroRoute ORM models."""


_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None


def build_engine(database_url: Optional[str] = None) -> Engine:
    """Create a SQLAlchemy engine configured for Supabase PostgreSQL."""
    url = (database_url or get_settings().database_url).strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured. Set a Supabase PostgreSQL URI in .env.")
    if not url.startswith("postgresql"):
        raise ValueError("Only Supabase PostgreSQL DATABASE_URL values are supported.")

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


def get_engine() -> Engine:
    """Return the singleton PostgreSQL engine."""
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def SessionLocal() -> Session:
    """Create a new database session bound to the current PostgreSQL engine."""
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
    """Dispose existing engine and rebind (used in tests or config reloads)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(database_url) if database_url else None
    _SessionLocal = None


def init_db() -> None:
    """Create all PostgreSQL tables and apply non-destructive column migrations."""
    from app.database import models  # noqa: F401 - register ORM metadata
    from app.database.migrations import apply_safe_migrations

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    apply_safe_migrations(engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a Supabase PostgreSQL session safely."""
    try:
        db = SessionLocal()
    except (RuntimeError, ValueError, SQLAlchemyError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Supabase PostgreSQL unavailable: {exc}",
        ) from exc
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> Tuple[bool, Optional[str]]:
    """Verify Supabase PostgreSQL connectivity without crashing on outage."""
    settings = get_settings()
    if not settings.database_url.strip():
        return False, "DATABASE_URL is not configured"
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except (RuntimeError, ValueError) as exc:
        return False, str(exc)
    except SQLAlchemyError as exc:
        return False, str(exc.__class__.__name__)
