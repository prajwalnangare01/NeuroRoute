from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote

import httpx

from app.providers.base import get_pooled_async_client

_FILLER_PREFIX = re.compile(
    r"^(?:can you\s+)?(?:please\s+)?(?:search(?:\s+for)?|look\s*up|lookup|find|tell me about|who\s+is|who\s+was|who\s+invented|who\s+founded|what\s+is|when\s+was|where\s+is|latest\s+on|population\s+of|ceo\s+of|headquarters\s+of)\s+",
    re.IGNORECASE,
)


@dataclass
class WebLookupResult:
    """Live Wikipedia external factual lookup result."""

    tool_name: str = "web_lookup"
    invoked: bool = False
    status: str = "skipped"
    search_query: str = ""
    title: str = ""
    source_url: str = ""
    summary: str = ""
    latency_ms: int = 0


def _clean_search_terms(prompt: str) -> str:
    cleaned = (prompt or "").strip()
    for _ in range(3):
        next_val = _FILLER_PREFIX.sub("", cleaned).strip()
        if next_val == cleaned:
            break
        cleaned = next_val
    cleaned = re.sub(r"\s+(?:on|in)\s+wikipedia\s*[?!.]*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(?:the|a|an)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[?!.]+$", "", cleaned).strip()
    return " ".join(cleaned.split()[:6])


async def run_web_lookup(
    prompt: str,
    *,
    timeout_seconds: float = 2.5,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> WebLookupResult:
    """Query Wikipedia public API for live external factual grounding without requiring paid search keys."""
    started = time.perf_counter()
    search_terms = _clean_search_terms(prompt)
    if not search_terms:
        return WebLookupResult(invoked=False, status="skipped", latency_ms=0)

    headers = {"User-Agent": "NeuroRoute/2.0 (https://github.com/prajwalnangare01/NeuroRoute)"}
    try:
        if transport is None:
            client = get_pooled_async_client(timeout_seconds)
            close_client = False
        else:
            client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)
            close_client = True

        try:
            search_resp = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "opensearch",
                    "search": search_terms,
                    "limit": 2,
                    "namespace": 0,
                    "format": "json",
                },
                headers=headers,
                timeout=timeout_seconds,
            )
            top_title = ""
            if search_resp.status_code < 400:
                payload = search_resp.json()
                titles = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
                top_title = str(titles[0]) if titles else ""

            if top_title:
                summary_resp = await client.get(
                    f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(top_title.replace(' ', '_'))}",
                    headers=headers,
                    timeout=timeout_seconds,
                )
                if summary_resp.status_code < 400:
                    summary_data = summary_resp.json()
                    extract = str(summary_data.get("extract") or "").strip()[:600]
                    page_url = (
                        ((summary_data.get("content_urls") or {}).get("desktop") or {}).get("page")
                        or f"https://en.wikipedia.org/wiki/{quote(top_title.replace(' ', '_'))}"
                    )
                    latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
                    return WebLookupResult(
                        invoked=True,
                        status="ok",
                        search_query=search_terms,
                        title=top_title,
                        source_url=page_url,
                        summary=extract or "No summary extract available.",
                        latency_ms=latency_ms,
                    )

            # Fallback to DuckDuckGo Instant Answer API if Wikipedia OpenSearch had no exact match
            ddg_resp = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": search_terms, "format": "json", "no_html": "1"},
                headers=headers,
                timeout=timeout_seconds,
            )
            if ddg_resp.status_code < 400:
                ddg_data = ddg_resp.json()
                abstract = str(ddg_data.get("AbstractText") or "").strip()[:600]
                if abstract:
                    latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
                    return WebLookupResult(
                        invoked=True,
                        status="ok",
                        search_query=search_terms,
                        title=str(ddg_data.get("Heading") or search_terms),
                        source_url=str(ddg_data.get("AbstractURL") or ""),
                        summary=abstract,
                        latency_ms=latency_ms,
                    )

            latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            return WebLookupResult(
                invoked=True,
                status="ok",
                search_query=search_terms,
                summary="No external summary matched that query directly.",
                latency_ms=latency_ms,
            )
        finally:
            if close_client:
                await client.aclose()
    except Exception as exc:
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        return WebLookupResult(
            invoked=True,
            status="error",
            search_query=search_terms,
            summary=f"External lookup unavailable ({exc})",
            latency_ms=latency_ms,
        )
