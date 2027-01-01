"""Fast path: simple goals answered directly, no planner/worker LLM steps.

A card like "53 guna 59 kitna hai" must not burn 100+ engine steps.
Arithmetic (safe AST eval), date/time. Anything else returns None and
the normal company flow runs.
"""
from __future__ import annotations

import ast
import operator
import re
from datetime import datetime

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}

_WORDS = [(r"\bguna\b|\bx\b|×", "*"), (r"\bplus\b|\bjod\b", "+"),
          (r"\bminus\b|\bghata\b", "-"), (r"\bbhaag\b|\bdivide\b", "/")]


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 12:
            raise ValueError("power too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("not arithmetic")


def try_fast(goal: str) -> str | None:
    text = (goal or "").strip().lower()
    if not text:
        return None
    if re.search(r"\b(time|samay|date|tarikh|aaj kya din)\b", text) and len(text) < 60:
        now = datetime.now()
        return f"Aaj {now:%d %B %Y} hai, samay {now:%H:%M} hai."
    expr = text
    for pattern, symbol in _WORDS:
        expr = re.sub(pattern, symbol, expr)
    expr = re.sub(r"[^0-9+\-*/().% ]", " ", expr).strip()
    expr = re.sub(r"\s+", " ", expr)
    # need at least one operator and two numbers, and the goal must be mostly the sum
    if not re.search(r"\d\s*[-+*/%]\s*\d", expr):
        return None
    if len(re.findall(r"[a-z]+", text)) > 6:
        return None
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except Exception:
        return None
    shown = int(value) if float(value).is_integer() else round(float(value), 6)
    return f"{expr.strip()} = {shown}"
