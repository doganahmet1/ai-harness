"""Harness servis katmanı: tüm bileşenleri bir araya getirir.

- Araç kayıt defteri (web, dosya, kod, plan, hafıza, bilgi bankası, skills, görsel, MCP)
- Kalıcı oturumlar ve geçmiş (özetlenmiş eski kısım + son mesajlar)
- System prompt ekleri (hafıza, skills, çalışma alanı dosyaları)
- Trace kaydı (data/traces/YYYY-MM-DD.jsonl)
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator

from .agent import Agent
from .guards import match_skills, skill_section
from .config import Settings, settings as default_settings
from .context import SUMMARY_PREFIX, Compactor, summary_messages
from .llm import LLMClient
from .mcp_client import MCPManager
from .rag import Embedder, KnowledgeBase
from .storage import Store
from .tools import default_registry
from .tools.base import ToolContext, ToolRegistry
from .tools.code import run_python_tool
from .tools.dates import date_calc_tool
from .tools.files import list_files_tool, read_file_tool, write_file_tool
from .tools.kb import kb_add_file_tool, kb_search_tool
from .tools.memory import forget_tool, memory_section, recall_tool, remember_tool
from .tools.plan import update_plan_tool
from .tools.skills import load_skill_tool, load_skills, skills_section
from .tools.vision import analyze_image_tool
from .workspace import human_size, list_files, workspace_dir


class Harness:
    def __init__(self, cfg: Settings | None = None, llm: LLMClient | None = None, store: Store | None = None,
                 embedder: Embedder | None = None):
        self.cfg = cfg or default_settings
        self.llm = llm or LLMClient(self.cfg)
        self.store = store or Store(Path(self.cfg.data_dir) / "harness.db")
        self.kb = KnowledgeBase(self.store, embedder or Embedder(self.cfg)) if self.cfg.kb_enabled else None
        self.skills = load_skills(self.cfg.skills_dir)
        self.mcp = MCPManager()
        self.compactor = Compactor(self.cfg.context_max_tokens, self.cfg.context_keep_recent)
        self.registry = self._build_registry()

    # ------------------------------------------------------------------ kurulum
    def _build_registry(self) -> ToolRegistry:
        reg = default_registry(web=True)
        for t in (date_calc_tool, list_files_tool, read_file_tool, write_file_tool, update_plan_tool):
            reg.register(t)
        if self.cfg.sandbox_backend != "none":
            reg.register(run_python_tool)
        if self.cfg.memory_enabled:
            for t in (remember_tool, recall_tool, forget_tool):
                reg.register(t)
        if self.kb is not None:
            reg.register(kb_search_tool)
            reg.register(kb_add_file_tool)
        if self.skills:
            reg.register(load_skill_tool)
        if self.cfg.vision_model:
            reg.register(analyze_image_tool)
        for name in self.cfg.tools_disabled.split(","):
            reg.unregister(name.strip())
        return reg

    async def startup(self) -> None:
        await self.mcp.start_from_config(self.cfg.mcp_config)
        self.mcp.register_tools(self.registry)
        for name in self.cfg.tools_disabled.split(","):
            self.registry.unregister(name.strip())

    async def shutdown(self) -> None:
        await self.mcp.close()

    def reload_skills(self) -> int:
        self.skills = load_skills(self.cfg.skills_dir)
        if self.skills:
            self.registry.register(load_skill_tool)
        return len(self.skills)

    # ------------------------------------------------------------------ yardımcılar
    def workspace(self, user_id: str, session_id: str) -> Path:
        return workspace_dir(self.cfg.data_dir, user_id, session_id)

    def extra_system(self, user_id: str, ws: Path | None, query: str = "") -> list[str]:
        sections = []
        if self.cfg.memory_enabled:
            sections.append(memory_section(self.store, user_id))
        sections.append(skills_section(self.skills))
        if self.cfg.intent_nudges and query:
            sections.append(skill_section(match_skills(query, self.skills)))
        if ws is not None:
            files = list_files(ws)
            if files:
                shown = files[:30]
                lines = "\n".join(f"- {f['path']} ({human_size(f['size'])})" for f in shown)
                more = f"\n(+{len(files) - 30} dosya daha)" if len(files) > 30 else ""
                sections.append("## Çalışma alanındaki dosyalar\nKullanıcı bunlardan bahsederse read_file / run_python ile "
                                "kullan; içeriğini tahmin etme.\n" + lines + more)
        return [s for s in sections if s]

    def history(self, session_id: str) -> list[dict[str, Any]]:
        """DB'deki mesajlardan model geçmişi: varsa en son özet + ondan sonraki mesajlar. '_id' alanı DB kimliği."""
        rows = self.store.messages(session_id)
        summary, covers = None, 0
        for r in rows:
            if r["role"] == "summary":
                summary, covers = r["content"], int(r["meta"].get("covers_until_id", 0))
        hist: list[dict[str, Any]] = summary_messages(summary) if summary else []
        for r in rows:
            if r["role"] in ("user", "assistant") and r["id"] > covers:
                hist.append({"role": r["role"], "content": r["content"], "_id": r["id"]})
        return hist

    def _trace(self, record: dict[str, Any]) -> None:
        d = Path(self.cfg.data_dir) / "traces"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{datetime.now():%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def make_agent(self) -> Agent:
        return Agent(llm=self.llm, tools=self.registry, cfg=self.cfg)

    def make_ctx(self, user_id: str, session_id: str, ws: Path | None) -> ToolContext:
        return ToolContext(user_id=user_id, session_id=session_id, workspace=ws, store=self.store, llm=self.llm,
                           cfg=self.cfg, state={"kb": self.kb, "skills": self.skills})

    # ------------------------------------------------------------------ sohbet
    async def chat_stream(self, user_id: str, session_id: str, text: str) -> AsyncIterator[dict[str, Any]]:
        sess = self.store.get_session(session_id, user_id)
        if sess is None:
            yield {"type": "error", "message": "Oturum bulunamadı"}
            return
        t0 = time.time()
        if not sess["title"]:
            self.store.rename_session(session_id, text.strip().splitlines()[0][:60] if text.strip() else "Yeni sohbet")
        uid_msg = self.store.add_message(session_id, "user", text)
        ws = self.workspace(user_id, session_id)
        hist = self.history(session_id)

        new_hist, info = await self.compactor.maybe_compact(hist, self.llm)
        if info:
            removed = hist[: info["removed"]]
            covers = max((m.get("_id") or 0) for m in removed) if removed else 0
            if covers:
                self.store.add_message(session_id, "summary", info["summary"], {"covers_until_id": covers})
            yield {"type": "compacted", "removed": info["removed"], "tokens_before": info["tokens_before"],
                   "tokens_after": info["tokens_after"]}
        messages = [{k: v for k, v in m.items() if k != "_id"} for m in new_hist]

        ctx = self.make_ctx(user_id, session_id, ws)
        files: list[dict[str, Any]] = []
        final: dict[str, Any] = {}
        tools_used: list[str] = []
        try:
            async for ev in self.make_agent().run_stream(messages, ctx=ctx, extra_system=self.extra_system(user_id, ws, text)):
                if ev["type"] == "file":
                    files.append(ev)
                elif ev["type"] == "tool_call":
                    tools_used.append(ev["name"])
                elif ev["type"] == "final":
                    final = ev
                    ev = {**ev, "files": _dedupe_files(files)}
                yield ev
        except Exception as e:  # model sunucusu hatası vb. kullanıcıya düzgün dönsün
            yield {"type": "error", "message": f"{type(e).__name__}: {e}"}
            self._trace({"ts": t0, "user": user_id, "session": session_id, "error": str(e), "question": text[:300]})
            return

        answer = final.get("answer", "")
        self.store.add_message(session_id, "assistant", answer, {
            "tools": final.get("tool_calls", []), "usage": final.get("usage", {}), "files": _dedupe_files(files),
            "steps": final.get("steps"), "duration_s": final.get("duration_s"), "reply_to": uid_msg})
        self._trace({"ts": t0, "user": user_id, "session": session_id, "question": text[:300], "answer": answer[:500],
                     "tools": tools_used, "usage": final.get("usage"), "steps": final.get("steps"),
                     "duration_s": final.get("duration_s"), "stopped": final.get("stopped_reason")})

    async def chat(self, user_id: str, session_id: str, text: str) -> dict[str, Any]:
        final: dict[str, Any] = {}
        events = []
        async for ev in self.chat_stream(user_id, session_id, text):
            if ev["type"] == "final":
                final = ev
            elif ev["type"] == "error":
                return ev
            elif ev["type"] != "token":
                events.append(ev)
        return {**final, "events": events}

    async def stateless_stream(self, user_id: str, messages: list[dict[str, Any]]) -> AsyncIterator[dict[str, Any]]:
        """OpenAI uyumlu uç için: geçmişi istemci gönderir; oturum kaydı yok, ortak bir çalışma alanı kullanılır."""
        ws = self.workspace(user_id, "openai")
        ctx = self.make_ctx(user_id, "openai", ws)
        hist, info = await self.compactor.maybe_compact([m for m in messages if m.get("role") in ("user", "assistant")],
                                                        self.llm)
        last = next((m.get("content") or "" for m in reversed(hist) if m.get("role") == "user"), "")
        async for ev in self.make_agent().run_stream(hist, ctx=ctx, extra_system=self.extra_system(user_id, ws, last)):
            yield ev


def _dedupe_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for f in files:
        seen[f["path"]] = {"path": f["path"], "size": f.get("size", 0)}
    return list(seen.values())


__all__ = ["Harness", "SUMMARY_PREFIX"]
