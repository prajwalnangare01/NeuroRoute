"""Clean SQLAlchemy ORM schema for NeuroRoute adaptive inference, chat, RAG, and benchmarks."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ChatSession(Base):
    """A ChatGPT-style conversation thread."""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), default="New Chat", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at, ChatMessage.id",
    )


class ChatMessage(Base):
    """Individual user or assistant turn with full adaptive execution trace and model attribution."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    # Model attribution & adaptive inference telemetry (populated for assistant messages)
    model_used: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    provider_used: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    tier_used: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # small | medium | large
    escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    escalated_from_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    early_stopped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    complexity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Complete dynamic graph, executed vs pruned nodes, RAG hits, tool outputs, and math scores
    route_trace: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    user_feedback: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1 (helpful) | -1 (unhelpful) | None
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    session: Mapped["ChatSession"] = relationship("ChatSession", back_populates="messages")
    stored_attachments: Mapped[List["ChatAttachment"]] = relationship(
        "ChatAttachment",
        back_populates="message",
        cascade="all, delete-orphan",
    )


class ChatAttachment(Base):
    """Persisted file bytes for a user chat attachment so users can view or download documents later."""

    __tablename__ = "chat_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attachment_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[int] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    modality: Mapped[str] = mapped_column(String(30), default="document", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    raw_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    message: Mapped["ChatMessage"] = relationship("ChatMessage", back_populates="stored_attachments")


class KnowledgeDocument(Base):
    """Document stored in NeuroRoute's RAG knowledge base."""

    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), default="text/plain", nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_builtin_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    chunks: Mapped[List["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk", back_populates="document", cascade="all, delete-orphan"
    )


class KnowledgeChunk(Base):
    """Chunked text block for BM25/TF-IDF retrieval."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text_content: Mapped[str] = mapped_column(Text, nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship("KnowledgeDocument", back_populates="chunks")


class ModelSpec(Base):
    """Executable model tier configuration and official pricing."""

    __tablename__ = "model_specs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)  # google | groq | openai
    tier: Mapped[str] = mapped_column(String(30), nullable=False)  # small | medium | large
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_audio: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_coding: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_reasoning: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, default=32768, nullable=False)
    input_cost_per_1m_usd: Mapped[float] = mapped_column(Float, nullable=False)
    output_cost_per_1m_usd: Mapped[float] = mapped_column(Float, nullable=False)
    typical_ttft_ms: Mapped[float] = mapped_column(Float, nullable=False)
    capability_score: Mapped[float] = mapped_column(Float, nullable=False)  # 0-100 baseline capability
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    total_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    positive_feedback_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    negative_feedback_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adaptive_score_offset: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class ScoringPolicy(Base):
    """Configurable priority weights for mathematical model selection."""

    __tablename__ = "scoring_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    priority_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    weight_capability: Mapped[float] = mapped_column(Float, nullable=False)
    weight_latency: Mapped[float] = mapped_column(Float, nullable=False)
    weight_cost: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    max_budget_per_query_usd: Mapped[float] = mapped_column(Float, default=0.02, nullable=False)
    approval_mode: Mapped[str] = mapped_column(String(40), default="auto", nullable=False)  # auto | ask_expensive
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BenchmarkRun(Base):
    """Fixed Heavy Pipeline vs. Adaptive NeuroRoute benchmark comparison run."""

    __tablename__ = "benchmark_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(40), nullable=False)  # live | simulated_offline
    total_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    results: Mapped[List["BenchmarkResult"]] = relationship(
        "BenchmarkResult", back_populates="run", cascade="all, delete-orphan"
    )


class BenchmarkResult(Base):
    """Per-case measured comparison between Fixed Pipeline and Adaptive NeuroRoute."""

    __tablename__ = "benchmark_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(String(60), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(30), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    pipeline: Mapped[str] = mapped_column(String(30), nullable=False)  # fixed | adaptive
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    components_executed: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    tokens_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    run: Mapped["BenchmarkRun"] = relationship("BenchmarkRun", back_populates="results")


class PromptCacheEntry(Base):
    """Exact + semantic fast-path cache storing verified high-confidence responses."""

    __tablename__ = "prompt_cache_entries"
    __table_args__ = (
        Index("ix_prompt_cache_scope_hash", "scope_key", "query_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    query_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    normalized_query: Mapped[str] = mapped_column(Text, nullable=False)
    original_query: Mapped[str] = mapped_column(Text, nullable=False)
    token_signature: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    scope_key: Mapped[str] = mapped_column(String(140), default="auto", nullable=False, index=True)
    requires_rag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    tier: Mapped[str] = mapped_column(String(30), nullable=False)
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False)
    complexity_difficulty: Mapped[str] = mapped_column(String(30), nullable=False)
    query_category: Mapped[str] = mapped_column(String(60), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_hit_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
