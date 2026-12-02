"""İnternetsiz temel araçlar: hesap makinesi, saat."""
from __future__ import annotations

import ast
import math
import operator
from datetime import datetime
from zoneinfo import ZoneInfo

from .base import Tool

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "log", "log10", "log2", "exp", "sin", "cos", "tan", "floor", "ceil", "factorial")}
_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max})
_CONSTS = {"pi": math.pi, "e": math.e}


def safe_eval(expr: str) -> float | int:
    """eval() kullanmadan güvenli aritmetik."""
    def ev(node: ast.AST):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("üs çok büyük")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Name) and node.id in _CONSTS:
            return _CONSTS[node.id]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"izin verilmeyen ifade: {ast.dump(node)[:80]}")

    return ev(ast.parse(expr.replace("^", "**").replace(",", "."), mode="eval"))


async def calculator(expression: str) -> str:
    result = safe_eval(expression)
    if isinstance(result, float) and result.is_integer() and abs(result) < 1e15:
        result = int(result)
    return f"{expression} = {result}"


async def current_time(timezone: str = "Europe/Istanbul") -> str:
    now = datetime.now(ZoneInfo(timezone))
    return now.strftime(f"%Y-%m-%d %H:%M:%S %A ({timezone})")


calculator_tool = Tool(
    name="calculator",
    description="Aritmetik hesaplama yapar. Toplama, çarpma, yüzde, üs, sqrt, log vb. Kafadan hesaplama yerine bunu kullan.",
    parameters={
        "type": "object",
        "properties": {"expression": {"type": "string", "description": "Örn: (1250*0.18)+1250 veya sqrt(144)"}},
        "required": ["expression"],
    },
    fn=calculator,
)

time_tool = Tool(
    name="current_time",
    description="Şu anki tarih ve saati döndürür.",
    parameters={
        "type": "object",
        "properties": {"timezone": {"type": "string", "description": "IANA saat dilimi, varsayılan Europe/Istanbul"}},
        "required": [],
    },
    fn=current_time,
)
