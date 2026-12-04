from app.api.benchmarks import router as benchmarks_router
from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.impact import router as impact_router
from app.api.knowledge import router as knowledge_router
from app.api.settings import router as settings_router

__all__ = [
    "benchmarks_router",
    "chat_router",
    "health_router",
    "impact_router",
    "knowledge_router",
    "settings_router",
]
