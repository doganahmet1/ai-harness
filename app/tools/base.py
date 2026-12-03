"""Araç (tool) altyapısı: her araç bir şema + async run fonksiyonu.

Oturum bilgisine (çalışma alanı, kullanıcı, depolama) ihtiyaç duyan araçlar `needs_ctx=True` ile tanımlanır;
bu durumda fonksiyon `ctx: ToolContext` anahtar argümanını da alır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Awaitable, Callable

if TYPE_CHECKING:  # döngüsel import olmasın
    from ..config import Settings
    from ..llm import LLMClient
    from ..storage import Store

ToolFn = Callable[..., Awaitable[str]]


@dataclass
class ToolContext:
    """Bir agent çalıştırması boyunca araçlara verilen bağlam."""
    user_id: str = "default"
    session_id: str = ""
    workspace: Path | None = None
    store: "Store | None" = None
    llm: "LLMClient | None" = None
    cfg: "Settings | None" = None
    events: list[dict[str, Any]] = field(default_factory=list)  # araçların UI'ya bildirdiği olaylar (plan vb.)
    state: dict[str, Any] = field(default_factory=dict)          # çalıştırma içi geçici durum

    def emit(self, event: dict[str, Any]) -> None:
        self.events.append(event)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema
    fn: ToolFn
    needs_ctx: bool = False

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

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    def copy(self) -> "ToolRegistry":
        new = ToolRegistry()
        new._tools = dict(self._tools)
        return new

    async def run(self, name: str, args: dict[str, Any], ctx: ToolContext | None = None) -> str:
        tool = self.get(name)
        if tool is None:
            return f"HATA: '{name}' adında araç yok. Mevcut araçlar: {', '.join(self.names())}"
        props = tool.parameters.get("properties", {})
        missing = [k for k in tool.parameters.get("required", []) if k not in args]
        if missing:
            return f"HATA: eksik parametre(ler): {', '.join(missing)}"
        clean = {k: v for k, v in args.items() if k in props}
        try:
            if tool.needs_ctx:
                return await tool.fn(**clean, ctx=ctx or ToolContext())
            return await tool.fn(**clean)
        except Exception as e:  # araç hatası modele geri bildirilir, döngü çökmez
            return f"HATA ({type(e).__name__}): {e}"
