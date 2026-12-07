from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    benchmarks_router,
    chat_router,
    health_router,
    impact_router,
    knowledge_router,
    settings_router,
)
from app.config import get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.seed import seed_initial_data
from app.database.session import SessionLocal, init_db
from app.inference_engine.prompt_cache import get_prompt_cache


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database tables, seed models/RAG docs, and warm provider TLS pools."""
    init_db()
    db = SessionLocal()
    try:
        from app.api.chat import list_sessions
        from app.api.impact import get_usage_impact
        from app.rag_engine.retriever import warm_kb_cache

        seed_initial_data(db)
        get_metadata_cache().warm(db)
        get_prompt_cache().warm(db)
        warm_kb_cache(db)
        list_sessions(db)
        get_usage_impact(db)
    finally:
        db.close()

    # Best-effort non-blocking TLS socket warm-up for sub-120ms first-query latency
    settings = get_settings()
    try:
        from app.providers.base import get_pooled_async_client

        client = get_pooled_async_client(settings.provider_timeout_seconds)
        if settings.groq_api_key:
            await client.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                timeout=3.0,
            )
    except Exception:
        pass
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="NeuroRoute — Self-Optimizing AI Inference Architecture (SNH'26 02SNH-AI-02)",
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
    app.include_router(chat_router)
    app.include_router(knowledge_router)
    app.include_router(benchmarks_router)
    app.include_router(impact_router)
    app.include_router(settings_router)
    return app


app = create_app()
