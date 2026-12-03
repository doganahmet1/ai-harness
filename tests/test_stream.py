"""Streaming: Ollama NDJSON ve OpenAI SSE akışları + olay üreten agent döngüsü."""
from __future__ import annotations

import asyncio
import json

import httpx

from app.agent import Agent
from app.config import Settings
from app.llm import LLMClient
from app.router import decide_think, needs_reasoning
from app.tools import default_registry


def run(coro):
    return asyncio.run(coro)


def collect(agen):
    async def _c():
        return [ev async for ev in agen]
    return run(_c())


def ollama_stream_server(turns: list[list[dict]]):
    """Her istek için bir NDJSON satır listesi döndürür."""
    seen: list[dict] = []
    queue = list(turns)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        body = json.loads(request.content)
        seen.append(body)
        lines = queue.pop(0)
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    return handler, seen


def test_ollama_stream_tokens_tool_and_final():
    handler, seen = ollama_stream_server([
        [{"message": {"role": "assistant", "content": "", "thinking": "hmm"}},
         {"message": {"role": "assistant", "content": "", "tool_calls": [
             {"function": {"name": "calculator", "arguments": {"expression": "6*7"}}}]}},
         {"message": {"content": ""}, "done": True, "eval_count": 5, "prompt_eval_count": 50, "eval_duration": 5e8}],
        [{"message": {"content": "Sonuç "}}, {"message": {"content": "42."}},
         {"message": {"content": ""}, "done": True, "eval_count": 3, "prompt_eval_count": 80, "eval_duration": 3e8}],
    ])
    cfg = Settings(llm_base_url="http://o:11434/v1", llm_model="qwen3:8b", llm_think="off")
    agent = Agent(llm=LLMClient(cfg, transport=httpx.MockTransport(handler)), tools=default_registry(web=False), cfg=cfg)
    events = collect(agent.run_stream([{"role": "user", "content": "6*7?"}]))
    types = [e["type"] for e in events]
    assert types[0] == "start" and types[-1] == "final"
    assert "tool_call" in types and "tool_result" in types
    tokens = "".join(e["text"] for e in events if e["type"] == "token")
    assert tokens == "Sonuç 42."
    final = events[-1]
    assert final["answer"] == "Sonuç 42." and final["usage"]["completion_tokens"] == 8
    assert seen[0]["stream"] is True and seen[0]["think"] is False


def test_openai_sse_stream_with_split_tool_args_and_think_tags():
    sse_turns = [
        [{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "calculator", "arguments": '{"expr'}}]}}]},
         {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'ession": "2+2"}'}}]}}]}],
        [{"choices": [{"delta": {"content": "<think>gizli"}}]}, {"choices": [{"delta": {"content": "</think>Cevap: 4"}}]},
         {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 4}}],
    ]
    queue = list(sse_turns)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m"}]})
        if request.url.path == "/api/ps":
            return httpx.Response(404)
        chunks = queue.pop(0)
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})

    cfg = Settings(llm_base_url="http://vllm:8000/v1", llm_model="m")
    agent = Agent(llm=LLMClient(cfg, transport=httpx.MockTransport(handler)), tools=default_registry(web=False), cfg=cfg)
    events = collect(agent.run_stream([{"role": "user", "content": "2+2"}]))
    call = next(e for e in events if e["type"] == "tool_call")
    assert call["args"] == {"expression": "2+2"}
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Cevap: 4"
    assert events[-1]["answer"] == "Cevap: 4"


def test_think_router():
    assert needs_reasoning("Bu bulmacayı adım adım çöz")
    assert needs_reasoning("Depoda 10. günün sonunda kaç palet olur?")
    assert not needs_reasoning("Merhaba, nasılsın?")
    assert decide_think("auto", "Merhaba") is False
    assert decide_think("auto", "olasılığı nedir?") is True
    assert decide_think("off", "adım adım") is False and decide_think("default", "x") is None


def test_run_collects_events_without_tokens():
    handler, _ = ollama_stream_server([])

    def h2(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "tamam"}, "eval_count": 1})

    cfg = Settings(llm_base_url="http://o:11434/v1", llm_model="qwen3:8b")
    res = run(Agent(llm=LLMClient(cfg, transport=httpx.MockTransport(h2)), tools=default_registry(web=False), cfg=cfg)
              .run([{"role": "user", "content": "x"}]))
    assert res.answer == "tamam" and [e["type"] for e in res.events] == ["start"]
