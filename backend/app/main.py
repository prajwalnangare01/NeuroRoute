"""FastAPI application entrypoint for NeuroRoute."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api.analytics import router as analytics_router
from app.api.demo_preview import router as demo_preview_router
from app.api.evaluation import router as evaluation_router
from app.api.health import router as health_router
from app.api.history import router as history_router
from app.api.models import router as models_router
from app.api.settings import router as settings_router
from app.config import get_settings
from app.database.seed import seed_initial_data
from app.database.session import SessionLocal, init_db

logger = logging.getLogger("neuroroute")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize Supabase PostgreSQL schema and seed baseline catalogue on startup."""
    settings = get_settings()
    if settings.is_database_configured:
        try:
            init_db()
            db = SessionLocal()
            try:
                seed_initial_data(db)
            finally:
                db.close()
        except (RuntimeError, ValueError, SQLAlchemyError) as exc:
            logger.warning("Supabase initialization skipped/deferred: %s", exc)
    else:
        logger.info("DATABASE_URL not configured; starting in degraded mode until Supabase is set.")
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Gemini-powered AI model evaluation and mathematical recommendation platform.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(models_router)
    app.include_router(settings_router)
    app.include_router(evaluation_router)
    app.include_router(history_router)
    app.include_router(analytics_router)
    app.include_router(demo_preview_router)

    @app.get("/")
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "architecture": "gemini_evaluation_and_mathematical_ranking",
            "docs": "/docs",
            "health": "/api/health",
        }

    return app


app = create_app()
