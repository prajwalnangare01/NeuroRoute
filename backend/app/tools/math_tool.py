from __future__ import annotations

import ast
import math
import operator
import re
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

_BINARY_OPS: Dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: Dict[type, Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS: Dict[str, Callable[..., float]] = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": math.factorial,
    "pow": pow,
}

_SAFE_CONSTS: Dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


@dataclass
class MathToolResult:
    """Deterministic mathematical calculation result."""

    tool_name: str = "math_solver"
    invoked: bool = False
    status: str = "skipped"
    expression: str = ""
    result_text: str = ""
    numeric_value: Optional[float] = None
    latency_ms: int = 0


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return _SAFE_CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent exceeds safe limit (1000).")
        return float(_BINARY_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return float(_UNARY_OPS[type(node.op)](_eval_node(node.operand)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        if node.keywords:
            raise ValueError("Keyword arguments are not supported.")
        args = [_eval_node(arg) for arg in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise ValueError(f"Unsupported AST node: {type(node).__name__}")


def safe_eval_math(expression: str) -> float:
    """Evaluate a pure mathematical expression safely using Python's AST (no eval)."""
    cleaned = expression.strip().replace("^", "**").replace(",", "")
    if len(cleaned) > 200:
        raise ValueError("Expression is too long.")
    tree = ast.parse(cleaned, mode="eval")
    return _eval_node(tree)


def _extract_math_expression(prompt: str) -> Optional[str]:
    text = re.sub(r"```.*?```", " ", (prompt or "").strip(), flags=re.DOTALL).strip()
    if not text:
        return None

    # Handle "X% of Y" phrases cleanly
    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:of)\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if pct_match:
        pct, base = pct_match.group(1), pct_match.group(2)
        return f"({pct} / 100) * {base}"

    # Look for explicit arithmetic / function call expressions
    func_pattern = re.search(
        r"((?:sqrt|sin|cos|tan|log10|log|exp|abs|round|ceil|floor|factorial|pow)\s*\([^()]+\)(?:\s*[-+*/^]\s*[\d.\w()]+)*)",
        text,
        re.IGNORECASE,
    )
    if func_pattern:
        return func_pattern.group(1)

    has_math_intent = bool(
        re.search(r"\b(?:calculate|compute|solve|evaluate|sum|multiply|divide|what is|equals?)\b|=", text, re.IGNORECASE)
    )
    arith_pattern = re.search(
        r"(?<![A-Za-z0-9_.-])(\(?\s*-?\d+(?:\.\d+)?(?:\s*(?:\*|\+|/|\^|%|\s-\s)\s*\(?\s*-?\d+(?:\.\d+)?\s*\)?)+)(?![A-Za-z0-9_.-])",
        text,
    )
    if arith_pattern:
        candidate = arith_pattern.group(1).strip()
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", candidate):
            return None
        # Avoid HTTP/date/version slash false positives like 12/06 or 24/7 unless math intent is explicit
        if "/" in candidate and not has_math_intent and not re.search(r"[*+^]", candidate):
            return None
        return candidate

    if has_math_intent:
        hyphen_sub = re.search(r"(?<![A-Za-z0-9_.-])(\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?)(?![A-Za-z0-9_.-])", text)
        if hyphen_sub:
            candidate = hyphen_sub.group(1).strip()
            if not re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", candidate):
                return candidate

    return None


def _format_number(val: float) -> str:
    if math.isfinite(val) and abs(val - round(val)) < 1e-12:
        return str(int(round(val)))
    return f"{val:.6f}".rstrip("0").rstrip(".")


def run_math_solver(prompt: str) -> MathToolResult:
    """Detect and solve mathematical expressions in the query deterministically."""
    started = time.perf_counter()
    expr = _extract_math_expression(prompt)
    if not expr:
        return MathToolResult(invoked=False, status="skipped", latency_ms=0)

    try:
        value = safe_eval_math(expr)
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        formatted = _format_number(value)
        return MathToolResult(
            invoked=True,
            status="ok",
            expression=expr,
            result_text=f"{expr} = {formatted}",
            numeric_value=value,
            latency_ms=latency_ms,
        )
    except Exception as exc:
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        return MathToolResult(
            invoked=True,
            status="error",
            expression=expr,
            result_text=f"Unable to evaluate expression '{expr}': {exc}",
            numeric_value=None,
            latency_ms=latency_ms,
        )
