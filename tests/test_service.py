"""Servis katmanı: oturumlar, kalıcı geçmiş, araç olayları, bağlam sıkıştırma, trace, system prompt ekleri."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx

from app.config import Settings
from app.context import Compactor, estimate_tokens
from app.llm import LLMClient
from app.service import Harness


def run(coro):
    return asyncio.run(coro)


class ScriptedOllama:
    """Sırayla cevap veren sahte Ollama. Her cevap: {"content": str} veya {"tool": name, "args": {...}}."""

    def __init__(self, replies: list[dict]):
        self.replies = list(replies)
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen3:8b"}, {"id": "bge-m3:latest"}]})
        if request.url.path == "/api/embed":
            body = json.loads(request.content)
            return httpx.Response(200, json={"embeddings": [[1.0, 0.0] for _ in body["input"]]})
        body = json.loads(request.content)
        self.requests.append(body)
        r = self.replies.pop(0) if self.replies else {"content": "varsayılan cevap"}
        msg = {"role": "assistant", "content": r.get("content", "")}
        if "tool" in r:
            msg["tool_calls"] = [{"function": {"name": r["tool"], "arguments": r.get("args", {})}}]
        done = {"done": True, "eval_count": 7, "prompt_eval_count": 100, "eval_duration": 1e8}
        if body.get("stream"):
            lines = [{"message": msg}, {"message": {"content": ""}, **done}]
            return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())
        return httpx.Response(200, json={"message": msg, **done})


def make_harness(tmp_path: Path, replies: list[dict], **cfg_kw) -> tuple[Harness, ScriptedOllama]:
    fake = ScriptedOllama(replies)
    cfg = Settings(llm_base_url="http://o:11434/v1", llm_model="qwen3:8b", data_dir=tmp_path,
                   sandbox_backend="local", mcp_config=tmp_path / "yok.json", **cfg_kw)
    llm = LLMClient(cfg, transport=httpx.MockTransport(fake.handler))
    return Harness(cfg, llm=llm), fake


def collect(agen):
    async def _c():
        return [e async for e in agen]
    return run(_c())


def test_session_chat_persists_and_traces(tmp_path):
    h, fake = make_harness(tmp_path, [{"content": "Merhaba Ahmet!"}])
    s = h.store.create_session("ahmet")
    events = collect(h.chat_stream("ahmet", s["id"], "Selam, bugün SAP raporu yazacağız"))
    assert events[-1]["type"] == "final" and events[-1]["answer"] == "Merhaba Ahmet!"
    msgs = h.store.messages(s["id"])
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert h.store.get_session(s["id"])["title"].startswith("Selam, bugün SAP")
    trace = list((tmp_path / "traces").glob("*.jsonl"))[0].read_text(encoding="utf-8")
    assert "Merhaba Ahmet" in trace
    assert fake.requests[0]["options"]["num_ctx"] == 16384
    # başka kullanıcı bu oturuma yazamaz
    assert collect(h.chat_stream("baska", s["id"], "x"))[0]["type"] == "error"


def test_tool_use_creates_file_event(tmp_path):
    h, fake = make_harness(tmp_path, [
        {"tool": "write_file", "args": {"path": "ozet.md", "content": "# Özet"}},
        {"content": "ozet.md dosyasını oluşturdum."},
    ])
    s = h.store.create_session("u")
    events = collect(h.chat_stream("u", s["id"], "özet dosyası oluştur"))
    types = [e["type"] for e in events]
    assert "tool_call" in types and "file" in types
    assert events[-1]["files"] == [{"path": "ozet.md", "size": len("# Özet".encode())}]
    assert (h.workspace("u", s["id"]) / "ozet.md").exists()
    assert h.store.messages(s["id"])[-1]["meta"]["files"][0]["path"] == "ozet.md"


def test_extra_system_has_memory_skills_and_files(tmp_path):
    h, fake = make_harness(tmp_path, [{"content": "tamam"}])
    s = h.store.create_session("u")
    h.store.add_memory("u", "Kısa cevap ister")
    ws = h.workspace("u", s["id"])
    (ws / "fatura.pdf").write_bytes(b"%PDF-1.4")
    collect(h.chat_stream("u", s["id"], "dosyama bak"))
    system = fake.requests[0]["messages"][0]["content"]
    assert "Kısa cevap ister" in system and "fatura.pdf" in system and "load_skill" in system
    tool_names = [t["function"]["name"] for t in fake.requests[0]["tools"]]
    assert {"read_file", "run_python", "remember", "kb_search", "load_skill", "update_plan"} <= set(tool_names)


def test_tools_disabled(tmp_path):
    h, _ = make_harness(tmp_path, [], tools_disabled="run_python, kb_add_file")
    assert "run_python" not in h.registry.names() and "kb_add_file" not in h.registry.names()


def test_compaction_persists_summary(tmp_path):
    h, fake = make_harness(tmp_path, [], context_max_tokens=200, context_keep_recent=2)
    s = h.store.create_session("u")
    for i in range(6):
        h.store.add_message(s["id"], "user", f"Soru {i}: " + "detay " * 40)
        h.store.add_message(s["id"], "assistant", f"Cevap {i}: " + "bilgi " * 40)
    fake.replies = [{"content": "- Kullanıcı 6 soru sordu; konu lojistik."}, {"content": "son cevap"}]
    events = collect(h.chat_stream("u", s["id"], "devam edelim"))
    comp = next(e for e in events if e["type"] == "compacted")
    assert comp["tokens_after"] < comp["tokens_before"]
    summaries = [m for m in h.store.messages(s["id"]) if m["role"] == "summary"]
    assert summaries and "lojistik" in summaries[0]["content"]
    # sonraki geçmiş özetle başlar ve eski mesajları içermez
    hist = h.history(s["id"])
    assert hist[0]["content"].startswith("[Önceki konuşmanın özeti]")
    assert not any("Soru 0" in (m.get("content") or "") for m in hist)
    # modele giden son istekte özet var
    sent = fake.requests[-1]["messages"]
    assert any("lojistik" in (m.get("content") or "") for m in sent)


def test_compactor_noop_and_user_boundary():
    comp = Compactor(max_tokens=10_000, keep_recent=2)
    short = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]

    class NoLLM:
        async def chat(self, *a, **k):
            raise AssertionError("çağrılmamalı")
    assert run(comp.maybe_compact(short, NoLLM())) == (short, None)
    assert estimate_tokens([{"role": "user", "content": "x" * 350}]) == 102


def test_model_error_becomes_error_event(tmp_path):
    cfg = Settings(llm_base_url="http://o:11434/v1", llm_model="qwen3:8b", data_dir=tmp_path, mcp_config=tmp_path / "x")

    def boom(request):
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        return httpx.Response(500, text="GPU dolu")
    h = Harness(cfg, llm=LLMClient(cfg, transport=httpx.MockTransport(boom)))
    s = h.store.create_session("u")
    events = collect(h.chat_stream("u", s["id"], "selam"))
    assert events[-1]["type"] == "error" and "500" in events[-1]["message"]
