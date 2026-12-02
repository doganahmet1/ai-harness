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
