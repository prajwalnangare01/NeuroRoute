"""Idempotent seed data for the Model Catalogue and Mathematical Scoring Profiles."""

from sqlalchemy.orm import Session

from app.database.models import ModelCapability, ModelCatalogueEntry, ScoringConfig

INITIAL_MODEL_CATALOGUE = [
    {
        "model_id": "gemini-2.5-flash",
        "display_name": "Gemini 2.5 Flash",
        "provider_name": "Google",
        "family": "Gemini 2.5",
        "context_window": 1048576,
        "max_output_tokens": 8192,
        "supported_modalities": ["text", "image", "document"],
        "input_cost_per_1m_usd": 0.15,
        "output_cost_per_1m_usd": 0.60,
        "pricing_source": "Google AI Gemini API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "Balanced speed/cost model with large context window.",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "debugging",
            "algorithmic_reasoning",
            "mathematical_reasoning",
            "logical_reasoning",
            "document_analysis",
            "summarization",
            "writing",
            "structured_extraction",
        ],
    },
    {
        "model_id": "gemini-2.5-pro",
        "display_name": "Gemini 2.5 Pro",
        "provider_name": "Google",
        "family": "Gemini 2.5",
        "context_window": 1048576,
        "max_output_tokens": 8192,
        "supported_modalities": ["text", "image", "document"],
        "input_cost_per_1m_usd": 1.25,
        "output_cost_per_1m_usd": 10.00,
        "pricing_source": "Google AI Gemini API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "High-reasoning flagship Gemini model for complex coding and analysis.",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "debugging",
            "algorithmic_reasoning",
            "mathematical_reasoning",
            "logical_reasoning",
            "document_analysis",
            "summarization",
            "research_comparison",
            "writing",
            "structured_extraction",
        ],
    },
    {
        "model_id": "gpt-4o-mini",
        "display_name": "GPT-4o mini",
        "provider_name": "OpenAI",
        "family": "GPT-4o",
        "context_window": 128000,
        "max_output_tokens": 16384,
        "supported_modalities": ["text", "image"],
        "input_cost_per_1m_usd": 0.15,
        "output_cost_per_1m_usd": 0.60,
        "pricing_source": "OpenAI API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "Reference entry only; NeuroRoute does not call OpenAI APIs.",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "summarization",
            "writing",
            "structured_extraction",
        ],
    },
    {
        "model_id": "gpt-4.1",
        "display_name": "GPT-4.1",
        "provider_name": "OpenAI",
        "family": "GPT-4.1",
        "context_window": 1047576,
        "max_output_tokens": 32768,
        "supported_modalities": ["text", "image"],
        "input_cost_per_1m_usd": 2.00,
        "output_cost_per_1m_usd": 8.00,
        "pricing_source": "OpenAI API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "Reference entry only; NeuroRoute does not call OpenAI APIs.",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "debugging",
            "algorithmic_reasoning",
            "mathematical_reasoning",
            "logical_reasoning",
            "document_analysis",
            "research_comparison",
            "writing",
            "structured_extraction",
        ],
    },
    {
        "model_id": "claude-sonnet-4",
        "display_name": "Claude Sonnet 4",
        "provider_name": "Anthropic",
        "family": "Claude 4",
        "context_window": 200000,
        "max_output_tokens": 16384,
        "supported_modalities": ["text", "image"],
        "input_cost_per_1m_usd": 3.00,
        "output_cost_per_1m_usd": 15.00,
        "pricing_source": "Anthropic API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "Reference entry only; NeuroRoute does not call Anthropic APIs.",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "debugging",
            "algorithmic_reasoning",
            "logical_reasoning",
            "document_analysis",
            "research_comparison",
            "writing",
            "structured_extraction",
        ],
    },
    {
        "model_id": "grok-3-mini",
        "display_name": "Grok 3 Mini",
        "provider_name": "xAI",
        "family": "Grok 3",
        "context_window": 131072,
        "max_output_tokens": 16384,
        "supported_modalities": ["text"],
        "input_cost_per_1m_usd": 0.30,
        "output_cost_per_1m_usd": 0.50,
        "pricing_source": "xAI API Pricing (Reference)",
        "pricing_updated_at": "2025-05-01",
        "reference_notes": "Reference entry only; NeuroRoute does not call xAI APIs.",
        "capabilities": [
            "general_knowledge",
            "code_generation",
            "algorithmic_reasoning",
            "mathematical_reasoning",
            "logical_reasoning",
            "summarization",
        ],
    },
    {
        "model_id": "llama-3.3-70b",
        "display_name": "Llama 3.3 70B",
        "provider_name": "Meta (Open Weights)",
        "family": "Llama 3.3",
        "context_window": 131072,
        "max_output_tokens": 8192,
        "supported_modalities": ["text"],
        "input_cost_per_1m_usd": None,
        "output_cost_per_1m_usd": None,
        "pricing_source": None,
        "pricing_updated_at": None,
        "reference_notes": "Open-weights reference model; host pricing varies by provider (shown as Not available).",
        "capabilities": [
            "general_knowledge",
            "education",
            "code_generation",
            "logical_reasoning",
            "summarization",
            "writing",
        ],
    },
]

INITIAL_SCORING_CONFIGS = [
    {
        "priority_name": "best_overall",
        "weight_suitability": 0.50,
        "weight_latency": 0.25,
        "weight_cost": 0.25,
        "complexity_adjustment_enabled": True,
        "is_default": True,
        "description": "Balanced weights across Gemini predicted suitability, latency, and cost efficiency.",
    },
    {
        "priority_name": "best_quality",
        "weight_suitability": 0.85,
        "weight_latency": 0.08,
        "weight_cost": 0.07,
        "complexity_adjustment_enabled": True,
        "is_default": False,
        "description": "Prioritizes predicted model suitability for complex reasoning, coding, and accuracy.",
    },
    {
        "priority_name": "fastest_response",
        "weight_suitability": 0.30,
        "weight_latency": 0.55,
        "weight_cost": 0.15,
        "complexity_adjustment_enabled": True,
        "is_default": False,
        "description": "Prioritizes lowest predicted response latency while preserving capability match.",
    },
    {
        "priority_name": "lowest_cost",
        "weight_suitability": 0.30,
        "weight_latency": 0.15,
        "weight_cost": 0.55,
        "complexity_adjustment_enabled": True,
        "is_default": False,
        "description": "Prioritizes lowest estimated cost while preserving capability match.",
    },
]


def seed_initial_data(db: Session) -> None:
    """Populate the model catalogue and scoring configurations idempotently."""
    for entry_data in INITIAL_MODEL_CATALOGUE:
        existing = (
            db.query(ModelCatalogueEntry)
            .filter(ModelCatalogueEntry.model_id == entry_data["model_id"])
            .first()
        )
        if existing is None:
            caps = entry_data["capabilities"]
            entry = ModelCatalogueEntry(
                model_id=entry_data["model_id"],
                display_name=entry_data["display_name"],
                provider_name=entry_data["provider_name"],
                family=entry_data["family"],
                context_window=entry_data["context_window"],
                max_output_tokens=entry_data["max_output_tokens"],
                supported_modalities=entry_data["supported_modalities"],
                input_cost_per_1m_usd=entry_data["input_cost_per_1m_usd"],
                output_cost_per_1m_usd=entry_data["output_cost_per_1m_usd"],
                pricing_source=entry_data["pricing_source"],
                pricing_updated_at=entry_data["pricing_updated_at"],
                reference_notes=entry_data["reference_notes"],
                is_enabled=True,
            )
            db.add(entry)
            db.flush()
            for cap in caps:
                db.add(ModelCapability(catalogue_entry_id=entry.id, capability=cap, supported=True))

    for s_data in INITIAL_SCORING_CONFIGS:
        existing_scoring = (
            db.query(ScoringConfig)
            .filter(ScoringConfig.priority_name == s_data["priority_name"])
            .first()
        )
        if existing_scoring is None:
            db.add(ScoringConfig(**s_data))

    db.commit()
