"""HTTP API + web arayüzü.

Arayüz:      GET  /                        (app/static/index.html)
Sağlık:      GET  /health
OpenAI:      POST /v1/chat/completions     (stream destekli), GET /v1/models
Oturumlar:   /api/sessions[/{id}]          (oluştur, listele, getir, yeniden adlandır, sil)
Sohbet:      POST /api/sessions/{id}/chat  (SSE olay akışı)
Dosyalar:    /api/sessions/{id}/files[/{path}]  (yükle, listele, indir, sil)
Bilgi bank.: /api/kb/docs, /api/kb/search
Hafıza:      /api/memory
Skills:      /api/skills, /api/skills/reload

Yetkilendirme: API_KEYS="kullanici:anahtar,..." ayarlıysa Authorization: Bearer <anahtar>, X-API-Key başlığı
veya ?key= parametresi gerekir. Boşsa kullanıcı X-User başlığından alınır (sadece 127.0.0.1'de çalıştır).
"""
from __future__ import annotations

import json
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from .config import settings
from .llm import LLMError
from .service import Harness
from .tools.code import docker_image_available
from .workspace import WorkspaceError, list_files, safe_filename, safe_path

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 50 * 1024 * 1024
USER_RE = re.compile(r"[^A-Za-z0-9._@-]")


# ------------------------------------------------------------------ modeller
class ChatMessage(BaseModel):
    role: str
    content: str | list[Any] | None = ""


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage]
    stream: bool | None = False


class SessionCreate(BaseModel):
    title: str = ""


class SessionPatch(BaseModel):
    title: str


class SessionChat(BaseModel):
    message: str


class KBSearch(BaseModel):
    query: str
    k: int = 5


def _text(content: Any) -> str:
    """OpenAI içerik dizisinden (text parçaları) düz metin."""
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return content or ""


def sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


# ------------------------------------------------------------------ uygulama
def create_app(harness: Harness | None = None) -> FastAPI:
    h = harness or Harness(settings)
    keys = {}
    for pair in (h.cfg.api_keys or "").split(","):
        if ":" in pair:
            u, k = pair.split(":", 1)
            if u.strip() and k.strip():
                keys[k.strip()] = u.strip()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await h.startup()
        yield
        await h.shutdown()

    app = FastAPI(title="ai-harness", version="0.2.0", lifespan=lifespan)
    app.state.harness = h

    def current_user(request: Request) -> str:
        if keys:
            token = request.headers.get("x-api-key") or request.query_params.get("key") or ""
            auth = request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
            if token not in keys:
                raise HTTPException(401, "Geçersiz veya eksik API anahtarı")
            return keys[token]
        return USER_RE.sub("_", request.headers.get("x-user") or "default")[:64] or "default"

    def own_session(sid: str, user: str) -> dict[str, Any]:
        s = h.store.get_session(sid, user)
        if s is None:
            raise HTTPException(404, "Oturum bulunamadı")
        return s

    # ---------------- genel ----------------
    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))

    @app.get("/health")
    async def health() -> dict[str, Any]:
        info: dict[str, Any] = {"llm_base_url": h.cfg.llm_base_url, "tools": h.registry.names(),
                                "skills": list(h.skills), "mcp": h.mcp.status(), "think": h.cfg.llm_think,
                                "num_ctx": h.cfg.llm_num_ctx, "sandbox": h.cfg.sandbox_backend,
                                "kb_docs": len(h.store.kb_docs()) if h.kb else None, "auth": bool(keys)}
        if h.cfg.sandbox_backend == "docker":
            info["sandbox_image_ready"] = await docker_image_available(h.cfg.sandbox_image)
        try:
            info["models"] = await h.llm.list_models()
            info["loaded"] = await h.llm.loaded_models()
            info["active_model"] = await h.llm.model()
            info["status"] = "ok"
        except Exception as e:
            info["status"] = "degraded"
            info["error"] = str(e)
        return info

    @app.get("/api/me")
    async def me(user: str = Depends(current_user)) -> dict[str, Any]:
        return {"user": user, "assistant_name": h.cfg.assistant_name, "auth": bool(keys)}

    # ---------------- OpenAI uyumlu ----------------
    @app.get("/v1/models")
    async def models() -> dict[str, Any]:
        return {"object": "list", "data": [{"id": "ai-harness", "object": "model", "owned_by": h.cfg.organization}]}

    @app.post("/v1/chat/completions", response_model=None)
    async def chat_completions(req: ChatRequest, user: str = Depends(current_user)):
        msgs = [{"role": m.role, "content": _text(m.content)} for m in req.messages]
        cid = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        created = int(time.time())
        model_name = f"ai-harness/{h.cfg.llm_model or 'auto'}"

        if req.stream:
            async def gen() -> AsyncIterator[str]:
                def chunk(delta: dict, finish: str | None = None) -> str:
                    return sse({"id": cid, "object": "chat.completion.chunk", "created": created, "model": model_name,
                                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})
                yield chunk({"role": "assistant"})
                try:
                    async for ev in h.stateless_stream(user, msgs):
                        if ev["type"] == "token":
                            yield chunk({"content": ev["text"]})
                        elif ev["type"] == "final" and not ev.get("answer"):
                            yield chunk({"content": "(boş cevap)"})
                except LLMError as e:
                    yield chunk({"content": f"\n[Hata: {e}]"})
                yield chunk({}, "stop")
                yield "data: [DONE]\n\n"
            return StreamingResponse(gen(), media_type="text/event-stream")

        final: dict[str, Any] = {}
        try:
            async for ev in h.stateless_stream(user, msgs):
                if ev["type"] == "final":
                    final = ev
        except LLMError as e:
            raise HTTPException(502, str(e)) from e
        usage = final.get("usage", {})
        return {"id": cid, "object": "chat.completion", "created": created, "model": model_name,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": final.get("answer", "")},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0),
                          "total_tokens": usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0)}}

    @app.post("/agent")
    async def run_agent(req: ChatRequest, user: str = Depends(current_user)) -> dict[str, Any]:
        msgs = [{"role": m.role, "content": _text(m.content)} for m in req.messages]
        final: dict[str, Any] = {}
        try:
            async for ev in h.stateless_stream(user, msgs):
                if ev["type"] == "final":
                    final = ev
        except LLMError as e:
            raise HTTPException(502, str(e)) from e
        return final

    # ---------------- oturumlar ----------------
    @app.post("/api/sessions")
    async def create_session(body: SessionCreate, user: str = Depends(current_user)) -> dict[str, Any]:
        return h.store.create_session(user, body.title)

    @app.get("/api/sessions")
    async def sessions(user: str = Depends(current_user)) -> list[dict[str, Any]]:
        return h.store.list_sessions(user)

    @app.get("/api/sessions/{sid}")
    async def get_session(sid: str, user: str = Depends(current_user)) -> dict[str, Any]:
        s = own_session(sid, user)
        msgs = [m for m in h.store.messages(sid) if m["role"] in ("user", "assistant")]
        return {**s, "messages": msgs, "files": list_files(h.workspace(user, sid))}

    @app.patch("/api/sessions/{sid}")
    async def rename(sid: str, body: SessionPatch, user: str = Depends(current_user)) -> dict[str, Any]:
        own_session(sid, user)
        h.store.rename_session(sid, body.title)
        return own_session(sid, user)

    @app.delete("/api/sessions/{sid}")
    async def delete_session(sid: str, user: str = Depends(current_user)) -> dict[str, Any]:
        own_session(sid, user)
        h.store.delete_session(sid)
        return {"deleted": sid}

    @app.post("/api/sessions/{sid}/chat")
    async def session_chat(sid: str, body: SessionChat, user: str = Depends(current_user)) -> StreamingResponse:
        own_session(sid, user)
        if not body.message.strip():
            raise HTTPException(400, "Boş mesaj")

        async def gen() -> AsyncIterator[str]:
            async for ev in h.chat_stream(user, sid, body.message):
                yield sse(ev)
            yield "data: [DONE]\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---------------- dosyalar ----------------
    @app.post("/api/sessions/{sid}/files")
    async def upload(sid: str, files: list[UploadFile] = File(...), user: str = Depends(current_user)) -> dict[str, Any]:
        own_session(sid, user)
        ws = h.workspace(user, sid)
        saved = []
        for f in files:
            data = await f.read()
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413, f"{f.filename}: 50 MB sınırı aşıldı")
            name = safe_filename(f.filename or "dosya")
            (ws / name).write_bytes(data)
            saved.append({"path": name, "size": len(data)})
        return {"saved": saved, "files": list_files(ws)}

    @app.get("/api/sessions/{sid}/files")
    async def files(sid: str, user: str = Depends(current_user)) -> list[dict[str, Any]]:
        own_session(sid, user)
        return list_files(h.workspace(user, sid))

    @app.get("/api/sessions/{sid}/files/{path:path}")
    async def download(sid: str, path: str, user: str = Depends(current_user)) -> FileResponse:
        own_session(sid, user)
        try:
            p = safe_path(h.workspace(user, sid), path)
        except WorkspaceError as e:
            raise HTTPException(400, str(e)) from e
        if not p.is_file():
            raise HTTPException(404, "Dosya yok")
        return FileResponse(p, filename=p.name)

    @app.delete("/api/sessions/{sid}/files/{path:path}")
    async def delete_file(sid: str, path: str, user: str = Depends(current_user)) -> dict[str, Any]:
        own_session(sid, user)
        try:
            p = safe_path(h.workspace(user, sid), path)
        except WorkspaceError as e:
            raise HTTPException(400, str(e)) from e
        if p.is_file():
            p.unlink()
        return {"deleted": path}

    # ---------------- bilgi bankası ----------------
    def need_kb():
        if h.kb is None:
            raise HTTPException(404, "Bilgi bankası kapalı (KB_ENABLED=0)")
        return h.kb

    @app.get("/api/kb/docs")
    async def kb_docs(user: str = Depends(current_user)) -> list[dict[str, Any]]:
        need_kb()
        return h.store.kb_docs()

    @app.post("/api/kb/docs")
    async def kb_add(file: UploadFile = File(...), title: str = Form(""), user: str = Depends(current_user)) -> dict[str, Any]:
        kb = need_kb()
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "50 MB sınırı aşıldı")
        tmp = h.workspace(user, "kb-upload") / safe_filename(file.filename or "belge")
        tmp.write_bytes(data)
        try:
            return await kb.add_file(tmp, title=title or tmp.name)
        except Exception as e:
            raise HTTPException(400, f"Belge eklenemedi: {e}") from e
        finally:
            tmp.unlink(missing_ok=True)

    @app.delete("/api/kb/docs/{doc_id}")
    async def kb_delete(doc_id: str, user: str = Depends(current_user)) -> dict[str, Any]:
        need_kb()
        if not h.store.delete_kb_doc(doc_id):
            raise HTTPException(404, "Belge yok")
        return {"deleted": doc_id}

    @app.post("/api/kb/search")
    async def kb_search(body: KBSearch, user: str = Depends(current_user)) -> list[dict[str, Any]]:
        return await need_kb().search(body.query, k=max(1, min(body.k, 20)))

    # ---------------- hafıza / skills ----------------
    @app.get("/api/memory")
    async def memory(user: str = Depends(current_user)) -> list[dict[str, Any]]:
        return h.store.memories(user)

    @app.delete("/api/memory/{mem_id}")
    async def memory_delete(mem_id: int, user: str = Depends(current_user)) -> dict[str, Any]:
        if not h.store.delete_memory(user, mem_id):
            raise HTTPException(404, "Kayıt yok")
        return {"deleted": mem_id}

    @app.delete("/api/memory")
    async def memory_clear(user: str = Depends(current_user)) -> dict[str, Any]:
        return {"deleted": h.store.clear_memories(user)}

    @app.get("/api/skills")
    async def skills(user: str = Depends(current_user)) -> list[dict[str, str]]:
        return [{"name": s.name, "description": s.description} for s in h.skills.values()]

    @app.post("/api/skills/reload")
    async def skills_reload(user: str = Depends(current_user)) -> dict[str, int]:
        return {"skills": h.reload_skills()}

    return app


app = create_app()
