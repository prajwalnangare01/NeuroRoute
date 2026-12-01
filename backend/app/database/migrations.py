"""Non-destructive idempotent PostgreSQL column migrations for existing Supabase tables."""

from sqlalchemy import text
from sqlalchemy.engine import Engine


SAFE_ALTER_STATEMENTS = [
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS status VARCHAR(30) NOT NULL DEFAULT 'active'",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS replacement_model_id VARCHAR(120)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_text_in BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_text_out BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_image_in BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_audio_in BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_audio_out BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_video_in BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_coding BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS supports_reasoning BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS compatibility_source_url VARCHAR(300)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS compatibility_verified_at VARCHAR(40)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS pricing_currency VARCHAR(10) NOT NULL DEFAULT 'USD'",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS caching_pricing_notes TEXT",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS long_context_pricing_notes TEXT",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS calculated_standard_cost_usd DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS pricing_url VARCHAR(300)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_name VARCHAR(150)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_score DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_score_min DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_score_max DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_methodology TEXT",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_source_url VARCHAR(300)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS benchmark_verified_at VARCHAR(40)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_seconds DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_min_seconds DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_max_seconds DOUBLE PRECISION",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_conditions TEXT",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_reasoning_effort VARCHAR(60)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_source_url VARCHAR(300)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS ttft_verified_at VARCHAR(40)",
    "ALTER TABLE model_catalogue ADD COLUMN IF NOT EXISTS data_provenance VARCHAR(80) NOT NULL DEFAULT 'verified_official_and_independent'",
    "ALTER TABLE query_evaluations ADD COLUMN IF NOT EXISTS catalogue_snapshot JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE query_evaluations ADD COLUMN IF NOT EXISTS scoring_weights_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE model_predictions ADD COLUMN IF NOT EXISTS confidence_reason TEXT",
    "ALTER TABLE model_predictions ADD COLUMN IF NOT EXISTS calibration_status VARCHAR(40) NOT NULL DEFAULT 'calibrated'",
    "ALTER TABLE model_predictions ADD COLUMN IF NOT EXISTS calibration_reason TEXT",
]


def apply_safe_migrations(engine: Engine) -> None:
    """Safely add new columns to existing Supabase PostgreSQL tables without data loss."""
    with engine.begin() as conn:
        for stmt in SAFE_ALTER_STATEMENTS:
            conn.execute(text(stmt))
