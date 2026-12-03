from __future__ import annotations

import ast
import json
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class CodeCheckResult:
    """Static syntax & structure inspection result for Python or JSON blocks."""

    tool_name: str = "code_validator"
    invoked: bool = False
    status: str = "skipped"
    language: str = ""
    summary: str = ""
    symbols: List[str] = field(default_factory=list)
    latency_ms: int = 0


def _extract_code_block(prompt: str) -> Optional[Tuple[str, str]]:
    match = re.search(r"```(python|py|json)\s*\n(.*?)```", prompt or "", re.DOTALL | re.IGNORECASE)
    if match:
        lang = match.group(1).lower()
        return ("python" if lang in ("python", "py") else "json", match.group(2).strip())

    # Heuristic for inline JSON object/array when user asks to validate/parse JSON
    lower = (prompt or "").lower()
    if "json" in lower:
        json_match = re.search(r"(\{.*\}|\[.*\])", prompt, re.DOTALL)
        if json_match:
            return ("json", json_match.group(1).strip())

    if any(kw in lower for kw in ("syntax", "python", "ast", "parse", "debug")) and ("def " in prompt or "import " in prompt):
        return ("python", prompt.strip())

    return None


def run_code_validator(prompt: str) -> CodeCheckResult:
    """Run static AST syntax checks (Python) or strict parser checks (JSON) without executing code."""
    started = time.perf_counter()
    extracted = _extract_code_block(prompt)
    if not extracted:
        return CodeCheckResult(invoked=False, status="skipped", latency_ms=0)

    lang, source = extracted
    if lang == "json":
        try:
            parsed = json.loads(source)
            latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            kind = type(parsed).__name__
            keys = list(parsed.keys())[:8] if isinstance(parsed, dict) else []
            summary = f"Valid JSON ({kind})" + (f" with keys: {', '.join(map(str, keys))}" if keys else "")
            return CodeCheckResult(
                invoked=True,
                status="ok",
                language="json",
                summary=summary,
                symbols=[str(k) for k in keys],
                latency_ms=latency_ms,
            )
        except json.JSONDecodeError as exc:
            latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            return CodeCheckResult(
                invoked=True,
                status="error",
                language="json",
                summary=f"JSON syntax error at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                latency_ms=latency_ms,
            )

    try:
        tree = ast.parse(source)
        symbols: List[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.append(node.name)
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        summary = "Valid Python syntax" + (
            f"; defined symbols: {', '.join(symbols[:10])}" if symbols else "; no top-level definitions detected"
        )
        return CodeCheckResult(
            invoked=True,
            status="ok",
            language="python",
            summary=summary,
            symbols=symbols[:10],
            latency_ms=latency_ms,
        )
    except SyntaxError as exc:
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        return CodeCheckResult(
            invoked=True,
            status="error",
            language="python",
            summary=f"Python syntax error at line {exc.lineno}, offset {exc.offset}: {exc.msg}",
            latency_ms=latency_ms,
        )
