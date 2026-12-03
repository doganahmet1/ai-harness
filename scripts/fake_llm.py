"""Geliştirme için sahte OpenAI uyumlu sunucu (GPU'ya dokunmadan uçtan uca test).

  uvicorn scripts.fake_llm:app --port 8999
Hesap içeren sorularda calculator aracını çağırır, diğerlerinde sabit cevap verir.
"""
from __future__ import annotations

import json
import re

from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/v1/models")
async def models():
    return {"data": [{"id": "fake-model"}]}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    msgs = body["messages"]
    last = msgs[-1]
    if last["role"] == "tool":
        m = re.search(r"= ([\d.]+)", last["content"])
        content = f"<think>hesapladım</think>Sonuç: {m.group(1) if m else '?'}"
        msg = {"role": "assistant", "content": content}
    elif body.get("tools") and re.search(r"\d+\s*[*x+/-]\s*\d+", last.get("content") or ""):
        expr = re.search(r"[\d.\s*+/()-]+", last["content"].replace("x", "*")).group(0).strip()
        msg = {"role": "assistant", "content": "", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "calculator", "arguments": json.dumps({"expression": expr})}}]}
    else:
        msg = {"role": "assistant", "content": "<think>...</think>Merhaba, ben sahte modelim."}
    return {"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 6}}


# ---------------- Ollama native taklidi (/api/*) ----------------
import asyncio as _asyncio  # noqa: E402

from fastapi.responses import StreamingResponse  # noqa: E402


def _ollama_reply(messages: list[dict], has_tools: bool) -> dict:
    last = messages[-1]
    user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    if last["role"] == "tool":
        return {"role": "assistant", "content": f"Araç sonucu alındı.\n\n**Özet:** {last['content'][:160]}"}
    if has_tools and "dosya" in user.lower():
        return {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "write_file", "arguments": {"path": "ornek.md", "content": "# Örnek\n\n- madde"}}}]}
    if has_tools and "plan" in user.lower():
        return {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "update_plan", "arguments": {"items": [
                {"text": "Veriyi oku", "status": "done"}, {"text": "Analiz et", "status": "in_progress"}]}}}]}
    if has_tools and re.search(r"\d+\s*[*x+/-]\s*\d+", user):
        expr = re.search(r"[\d.\s*+/()-]+", user.replace("x", "*")).group(0).strip()
        return {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "calculator", "arguments": {"expression": expr}}}]}
    return {"role": "assistant", "content": "Merhaba! Ben sahte modelim.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n- birinci\n- ikinci"}


@app.get("/api/ps")
async def ps():
    return {"models": [{"name": "fake-model"}]}


@app.post("/api/embed")
async def embed(req: Request):
    body = await req.json()
    return {"embeddings": [[float(len(t) % 7), 1.0, float(t.count("a"))] for t in body["input"]]}


@app.post("/api/chat")
async def ochat(req: Request):
    body = await req.json()
    msg = _ollama_reply(body["messages"], bool(body.get("tools")))
    done = {"done": True, "eval_count": 12, "prompt_eval_count": 300, "eval_duration": 4e8, "prompt_eval_duration": 1e8}
    if not body.get("stream"):
        return {"message": msg, **done}

    async def gen():
        text = msg.get("content", "")
        for i in range(0, len(text), 6):
            yield json.dumps({"message": {"role": "assistant", "content": text[i:i + 6]}}) + "\n"
            await _asyncio.sleep(0.01)
        if msg.get("tool_calls"):
            yield json.dumps({"message": {"role": "assistant", "content": "", "tool_calls": msg["tool_calls"]}}) + "\n"
        yield json.dumps({"message": {"content": ""}, **done}) + "\n"
    return StreamingResponse(gen(), media_type="application/x-ndjson")
