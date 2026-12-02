"""HTTP API: OpenAI uyumlu /v1/chat/completions + /agent (trace'li) + /health."""
from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .agent import Agent
from .config import settings
from .llm import LLMError

app = FastAPI(title="ai-harness", version="0.1.0")
agent = Agent()


class ChatMessage(BaseModel):
    role: str
    content: str | None = ""


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage]
    stream: bool | None = False


@app.get("/health")
async def health() -> dict[str, Any]:
    try:
        models = await agent.llm.list_models()
        return {"status": "ok", "llm_base_url": settings.llm_base_url, "models": models,
                "active_model": await agent.llm.model(), "tools": agent.tools.names()}
    except Exception as e:
        return {"status": "degraded", "llm_base_url": settings.llm_base_url, "error": str(e)}


async def _run(req: ChatRequest):
    if req.stream:
        raise HTTPException(400, "stream henüz desteklenmiyor (v0.2'de gelecek)")
    try:
        return await agent.run([m.model_dump() for m in req.messages])
    except LLMError as e:
        raise HTTPException(502, str(e)) from e


@app.post("/agent")
async def run_agent(req: ChatRequest) -> dict[str, Any]:
    return (await _run(req)).to_dict()


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest) -> dict[str, Any]:
    res = await _run(req)
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": f"ai-harness/{await agent.llm.model()}",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": res.answer}, "finish_reason": "stop"}],
        "usage": {**res.usage, "total_tokens": sum(res.usage.values())},
    }


@app.get("/v1/models")
async def models() -> dict[str, Any]:
    return {"object": "list", "data": [{"id": "ai-harness", "object": "model", "owned_by": settings.organization}]}
