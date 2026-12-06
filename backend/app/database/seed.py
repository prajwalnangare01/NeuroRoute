"""Idempotent seed data: executable model tiers, scoring policies, and sample RAG documents."""

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import KnowledgeChunk, KnowledgeDocument, ModelSpec, ScoringPolicy


def build_initial_models():
    settings = get_settings()
    return [
        {
            "model_id": settings.groq_small_model,
            "display_name": "ALLaM 2 7B",
            "provider": "groq",
            "tier": "small",
            "supports_vision": False,
            "supports_audio": False,
            "supports_coding": True,
            "supports_reasoning": False,
            "context_window": 8192,
            "input_cost_per_1m_usd": 0.05,
            "output_cost_per_1m_usd": 0.10,
            "typical_ttft_ms": 95.0,
            "capability_score": 68.0,
        },
        {
            "model_id": settings.gemini_fast_model,
            "display_name": "Gemini 3.5 Flash-Lite",
            "provider": "google",
            "tier": "small",
            "supports_vision": True,
            "supports_audio": True,
            "supports_coding": True,
            "supports_reasoning": True,
            "context_window": 1000000,
            "input_cost_per_1m_usd": 0.30,
            "output_cost_per_1m_usd": 2.50,
            "typical_ttft_ms": 420.0,
            "capability_score": 75.0,
        },
        {
            "model_id": settings.groq_medium_model,
            "display_name": "Qwen 3.8 27B",
            "provider": "groq",
            "tier": "medium",
            "supports_vision": False,
            "supports_audio": False,
            "supports_coding": True,
            "supports_reasoning": True,
            "context_window": 131072,
            "input_cost_per_1m_usd": 0.25,
            "output_cost_per_1m_usd": 0.60,
            "typical_ttft_ms": 260.0,
            "capability_score": 85.0,
        },
        {
            "model_id": settings.groq_large_model,
            "display_name": "GPT-OSS 120B",
            "provider": "groq",
            "tier": "large",
            "supports_vision": False,
            "supports_audio": False,
            "supports_coding": True,
            "supports_reasoning": True,
            "context_window": 131072,
            "input_cost_per_1m_usd": 0.50,
            "output_cost_per_1m_usd": 1.50,
            "typical_ttft_ms": 480.0,
            "capability_score": 93.0,
        },
        {
            "model_id": settings.gemini_strong_model,
            "display_name": "Gemini 3.5 Flash",
            "provider": "google",
            "tier": "large",
            "supports_vision": True,
            "supports_audio": True,
            "supports_coding": True,
            "supports_reasoning": True,
            "context_window": 131072,
            "input_cost_per_1m_usd": 0.50,
            "output_cost_per_1m_usd": 2.50,
            "typical_ttft_ms": 750.0,
            "capability_score": 91.0,
        },
        {
            "model_id": settings.openai_model,
            "display_name": "GPT-4o mini",
            "provider": "openai",
            "tier": "medium",
            "supports_vision": True,
            "supports_audio": False,
            "supports_coding": True,
            "supports_reasoning": True,
            "input_cost_per_1m_usd": 0.15,
            "output_cost_per_1m_usd": 0.60,
            "typical_ttft_ms": 650.0,
            "capability_score": 82.0,
        },
    ]


INITIAL_POLICIES = [
    {
        "priority_name": "balanced",
        "weight_capability": 0.40,
        "weight_latency": 0.30,
        "weight_cost": 0.30,
        "confidence_threshold": 0.75,
        "is_default": True,
    },
    {
        "priority_name": "quality",
        "weight_capability": 0.75,
        "weight_latency": 0.15,
        "weight_cost": 0.10,
        "confidence_threshold": 0.80,
        "is_default": False,
    },
    {
        "priority_name": "speed",
        "weight_capability": 0.25,
        "weight_latency": 0.60,
        "weight_cost": 0.15,
        "confidence_threshold": 0.70,
        "is_default": False,
    },
    {
        "priority_name": "cost",
        "weight_capability": 0.25,
        "weight_latency": 0.15,
        "weight_cost": 0.60,
        "confidence_threshold": 0.70,
        "is_default": False,
    },
]

BUILTIN_RAG_DOCS = [
    {
        "doc_uid": "doc_neuroroute_architecture",
        "filename": "NeuroRoute_Architecture_Guide.md",
        "content": (
            "NeuroRoute is a self-optimizing AI inference architecture designed for adaptive routing. "
            "Instead of sending every prompt through a fixed heavy LLM, NeuroRoute runs an Input Processor, "
            "a Complexity Estimator, and a Dynamic Model/Tool Graph Generator. Easy prompts execute on a "
            "small fast tier (such as Llama 3.1 8B or Gemini Flash-Lite) and terminate early when output "
            "confidence exceeds the threshold (default 0.75). Moderate prompts selectively invoke local BM25 "
            "RAG retrieval or safe math/code verification tools. High-risk or low-confidence answers "
            "automatically escalate to a stronger reasoning/verifier model."
        ),
    },
    {
        "doc_uid": "doc_enterprise_sla_policy",
        "filename": "Sample_Company_Policy_and_SLA.md",
        "content": (
            "Apex Cloud Engineering SLA Policy (Internal Reference): Standard API uptime target is 99.9%. "
            "Refund window for annual enterprise subscriptions is 14 calendar days from invoice date, "
            "subject to usage under 10,000 API calls. Escalation SLA for P1 production incidents is 15 minutes, "
            "and P2 incidents must be acknowledged within 2 hours. Rate limit for Free Tier is 30 requests per minute."
        ),
    },
]


def seed_initial_data(db: Session) -> None:
    """Seed executable model specs, scoring policies, and sample RAG knowledge documents."""
    legacy_ids = ("llama-3.1-8b-instant", "llama-3.3-70b-versatile", "gemini-3.8-flash", "openai/gpt-oss-20b")
    db.query(ModelSpec).filter(ModelSpec.model_id.in_(legacy_ids)).delete(synchronize_session=False)

    for m_data in build_initial_models():
        existing = db.query(ModelSpec).filter(ModelSpec.model_id == m_data["model_id"]).first()
        if existing is None:
            db.add(ModelSpec(**m_data))

    for p_data in INITIAL_POLICIES:
        existing_p = (
            db.query(ScoringPolicy).filter(ScoringPolicy.priority_name == p_data["priority_name"]).first()
        )
        if existing_p is None:
            db.add(ScoringPolicy(**p_data))

    for d_data in BUILTIN_RAG_DOCS:
        existing_d = (
            db.query(KnowledgeDocument).filter(KnowledgeDocument.doc_uid == d_data["doc_uid"]).first()
        )
        if existing_d is None:
            doc = KnowledgeDocument(
                doc_uid=d_data["doc_uid"],
                filename=d_data["filename"],
                content_type="text/markdown",
                char_count=len(d_data["content"]),
                chunk_count=1,
                is_builtin_sample=True,
            )
            db.add(doc)
            db.flush()
            db.add(KnowledgeChunk(document_id=doc.id, chunk_index=0, text_content=d_data["content"]))

    db.commit()
