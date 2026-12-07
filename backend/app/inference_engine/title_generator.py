"""Generate concise ChatGPT-style conversation titles on the first response turn."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Optional, Sequence

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.meta_cache import get_metadata_cache
from app.providers.base import ProviderConfigError, ProviderExecutionError
from app.providers.registry import ProviderRegistry
from app.tools.file_parser import ParsedAttachment

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

_LEADING_FILLER_PATTERNS = [
    r"^(?:hi|hello|hey|dear)\b[,!.\s]*",
    r"^(?:can|could|would|will)\s+you\s+(?:please\s+)?",
    r"^(?:please\s+)",
    r"^(?:help\s+me\s+(?:to\s+)?|show\s+me\s+(?:how\s+to\s+)?|tell\s+me\s+(?:about\s+)?)",
    r"^(?:explain\s+(?:to\s+me\s+)?(?:about\s+)?|describe\s+)",
    r"^(?:give\s+me\s+(?:a|an|the)?\s*|write\s+(?:me\s+)?(?:a|an|the)?\s*|create\s+(?:a|an|the)?\s*|build\s+(?:a|an|the)?\s*|generate\s+(?:a|an|the)?\s*)",
    r"^(?:according\s+to\s+(?:the\s+)?)",
    r"^(?:what\s+(?:is|are|was|were)\s+(?:the\s+|a\s+|an\s+)?)",
    r"^(?:how\s+(?:do|can|should|does|to)\s+(?:i|we|you|it)?\s*)",
    r"^(?:why\s+(?:is|are|does|do)\s+(?:the\s+)?)",
    r"^(?:analyze\s+and\s+summarize\s+(?:the\s+attached\s+(?:document|image|audio|file)\s*:\s*)?)",
    r"^(?:summarize\s+(?:the\s+)?)",
]

_LOWERCASE_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "vs", "with"}
_ACRONYMS = {
    "ai", "api", "aws", "cpu", "css", "db", "dns", "gcp", "gpu", "html", "http",
    "https", "json", "jwt", "llm", "ml", "ocr", "p1", "p2", "pdf", "rag", "rest",
    "sla", "sql", "sse", "tls", "ttft", "ui", "url", "ux", "xml", "yaml",
}


def _smart_title_case(text: str) -> str:
    words = text.split()
    out = []
    for idx, word in enumerate(words):
        bare = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", word)
        lower = bare.lower()
        if lower in _ACRONYMS:
            styled = word.replace(bare, bare.upper())
        elif idx > 0 and idx < len(words) - 1 and lower in _LOWERCASE_WORDS:
            styled = word.lower()
        elif any(c.isupper() for c in bare[1:]):
            # Preserve camelCase / PascalCase identifiers like FastAPI or NeuroRoute
            styled = word
        else:
            styled = word[:1].upper() + word[1:].lower() if word else word
        out.append(styled)
    return " ".join(out)


def _sanitize_generated_title(raw: str) -> str:
    cleaned = _THINK_BLOCK_RE.sub("", raw or "").strip()
    first_line = next((line.strip() for line in cleaned.splitlines() if line.strip()), "")
    if not first_line:
        return ""
    # Strip quotes/markdown first so prefixes like '"Title: ..."' are caught too
    first_line = first_line.strip(" \"'`*_")
    first_line = re.sub(r"^(?:title|topic|subject|summary)\s*[:\-]\s*", "", first_line, flags=re.IGNORECASE)
    first_line = re.sub(r"^[#>*`\-\s]+", "", first_line)
    first_line = first_line.strip(" \"'`*_.,:;!?")
    first_line = re.sub(r"\s+", " ", first_line).strip()
    if len(first_line) > 55:
        first_line = first_line[:55].rsplit(" ", 1)[0].strip(" ,:-")
    return first_line


def heuristic_conversation_title(
    query: str,
    answer_text: str = "",
    attachments: Optional[Sequence[ParsedAttachment]] = None,
) -> str:
    """Build a concise 2-6 word topic title without relying on an external LLM call."""
    items = list(attachments or [])
    cleaned = _CODE_BLOCK_RE.sub(" ", query or "")
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = " ".join(cleaned.strip().split())

    # If the user sent only attachment(s) or the auto-generated attachment prompt
    if items and (
        not cleaned
        or cleaned.lower().startswith("analyze and summarize the attached")
    ):
        first = items[0]
        stem = re.sub(r"[_\-]+", " ", Path(first.filename).stem).strip()
        kind = "Image Analysis" if first.modality == "image" else ("Audio Summary" if first.modality == "audio" else "Document Summary")
        if stem and stem.lower() not in {"image", "upload", "attachment", "file", "document"}:
            return _smart_title_case(f"{stem} {kind}"[:55]).strip()
        return kind

    topic = cleaned
    for _ in range(3):
        prev = topic
        for pat in _LEADING_FILLER_PATTERNS:
            topic = re.sub(pat, "", topic, flags=re.IGNORECASE).strip()
        if topic == prev:
            break

    topic = re.sub(r"\s+(?:please|for me|in detail|step by step)\b[?.!]*$", "", topic, flags=re.IGNORECASE)
    topic = topic.strip(" \"'`.,:;!?-")
    words = [w for w in topic.split() if w]

    if len(words) < 2 and answer_text:
        # Try extracting a clean markdown heading from the first response
        heading = re.search(r"^#{1,3}\s+([^\n]+)", answer_text, flags=re.MULTILINE)
        if heading:
            candidate = _sanitize_generated_title(heading.group(1))
            if candidate:
                return _smart_title_case(" ".join(candidate.split()[:6]))

    if not words:
        words = cleaned.split()

    if not words:
        return "New Chat"

    selected = words[:6]
    trailing_weak = _LOWERCASE_WORDS | {
        "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
        "is", "are", "was", "were", "it", "this", "that",
    }
    while len(selected) > 2 and selected[-1].lower() in trailing_weak:
        selected.pop()

    title = " ".join(selected).rstrip(".,:;!?-")
    if len(title) > 55:
        title = title[:55].rsplit(" ", 1)[0].rstrip(".,:;!?-")
    return _smart_title_case(title) or "New Chat"


def _pick_title_model(db: Session, registry: ProviderRegistry):
    models, _, _ = get_metadata_cache().get_bundle(db)
    candidates = [
        m
        for m in models
        if getattr(m, "is_enabled", True) and registry.is_provider_configured(getattr(m, "provider", ""))
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda m: (
            0 if getattr(m, "tier", "") == "small" else (1 if getattr(m, "tier", "") == "medium" else 2),
            float(getattr(m, "typical_ttft_ms", 500.0)),
        )
    )
    return candidates[0]


async def generate_conversation_title(
    *,
    db: Session,
    query: str,
    answer_text: str,
    attachments: Optional[Sequence[ParsedAttachment]] = None,
    settings: Optional[Settings] = None,
    allow_llm: bool = True,
) -> str:
    """Generate a ChatGPT-style descriptive title after the first response, falling back cleanly offline."""
    cfg = settings or get_settings()
    fallback = heuristic_conversation_title(query=query, answer_text=answer_text, attachments=attachments)
    if not allow_llm:
        return fallback
    registry = ProviderRegistry.from_settings(cfg)
    spec = _pick_title_model(db, registry)
    if spec is None:
        return fallback

    att_note = ""
    if attachments:
        names = ", ".join(a.filename for a in attachments[:3])
        att_note = f"\nAttachments: {names}"

    user_prompt = (
        f"User prompt: {(query or '').strip()[:500]}{att_note}\n"
        f"Assistant response excerpt: {(answer_text or '').strip()[:450]}"
    )
    system_prompt = (
        "Generate a concise, descriptive conversation title (2 to 6 words, Title Case) summarizing what this conversation is about. "
        "Return ONLY the title — no quotes, no 'Title:' prefix, no emojis, and no trailing punctuation."
    )

    try:
        executor = registry.get(spec.provider)
        res = await asyncio.wait_for(
            executor.execute(
                model_id=spec.model_id,
                prompt=user_prompt,
                system_prompt=system_prompt,
                max_output_tokens=32,
                temperature=0.2,
                input_cost_per_1m_usd=spec.input_cost_per_1m_usd,
                output_cost_per_1m_usd=spec.output_cost_per_1m_usd,
            ),
            timeout=5.0,
        )
        cleaned = _sanitize_generated_title(res.text)
        word_count = len(cleaned.split())
        if cleaned and 1 <= word_count <= 8:
            return cleaned
    except (ProviderConfigError, ProviderExecutionError, asyncio.TimeoutError, Exception):
        pass

    return fallback
