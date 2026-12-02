"""Araç (tool) altyapısı: her araç bir şema + async run fonksiyonu."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

ToolFn = Callable[..., Awaitable[str]]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema
    fn: ToolFn

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    async def run(self, name: str, args: dict[str, Any]) -> str:
        tool = self.get(name)
        if tool is None:
            return f"HATA: '{name}' adında araç yok. Mevcut araçlar: {', '.join(self.names())}"
        allowed = set(tool.parameters.get("properties", {}))
        missing = [k for k in tool.parameters.get("required", []) if k not in args]
        if missing:
            return f"HATA: eksik parametre(ler): {', '.join(missing)}"
        clean = {k: v for k, v in args.items() if k in allowed}
        try:
            return await tool.fn(**clean)
        except Exception as e:  # araç hatası modele geri bildirilir, döngü çökmez
            return f"HATA ({type(e).__name__}): {e}"
