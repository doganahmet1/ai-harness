"""HTTP API: yetkilendirme, oturumlar, SSE sohbet, dosyalar, bilgi bankası, hafıza, OpenAI uyumlu uçlar, arayüz."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import LLMClient
from app.main import create_app
from app.rag import Embedder
from app.service import Harness
from tests.test_service import ScriptedOllama


def build(tmp_path, replies, **kw):
    fake = ScriptedOllama(replies)
    cfg = Settings(llm_base_url="http://o:11434/v1", llm_model="qwen3:8b", data_dir=tmp_path, sandbox_backend="local",
                   mcp_config=tmp_path / "yok.json", **kw)
    transport = httpx.MockTransport(fake.handler)
    h = Harness(cfg, llm=LLMClient(cfg, transport=transport), embedder=Embedder(cfg, transport=transport))
    return TestClient(create_app(h)), fake


def sse_events(text: str) -> list[dict]:
    out = []
    for block in text.split("\n\n"):
        block = block.strip()
        if block.startswith("data:") and block[5:].strip() != "[DONE]":
            out.append(json.loads(block[5:]))
    return out


def test_ui_and_health(tmp_path):
    c, _ = build(tmp_path, [])
    with c:
        r = c.get("/")
        assert r.status_code == 200 and "<title>Genel AI</title>" in r.text
        h = c.get("/health").json()
        assert h["status"] == "ok" and "run_python" in h["tools"] and "sap-odata" in h["skills"]


def test_session_flow_with_files(tmp_path):
    c, fake = build(tmp_path, [
        {"tool": "read_file", "args": {"path": "not.txt"}},
        {"content": "Dosyada 42 yazıyor."},
    ])
    with c:
        s = c.post("/api/sessions", json={}).json()
        up = c.post(f"/api/sessions/{s['id']}/files", files=[("files", ("not.txt", b"Cevap: 42", "text/plain"))]).json()
        assert up["saved"][0]["path"] == "not.txt"
        r = c.post(f"/api/sessions/{s['id']}/chat", json={"message": "Dosyada ne yazıyor?"})
        events = sse_events(r.text)
        assert [e["type"] for e in events][0] == "start"
        assert any(e["type"] == "tool_result" and "42" in e["output_preview"] for e in events)
        assert events[-1]["type"] == "final" and "42" in events[-1]["answer"]
        detail = c.get(f"/api/sessions/{s['id']}").json()
        assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
        assert detail["title"].startswith("Dosyada ne")
        assert c.get(f"/api/sessions/{s['id']}/files/not.txt").content == b"Cevap: 42"
        assert c.get(f"/api/sessions/{s['id']}/files/..%2F..%2Fharness.db").status_code in (400, 404)
        assert c.get("/api/sessions").json()[0]["id"] == s["id"]
        assert c.delete(f"/api/sessions/{s['id']}/files/not.txt").json() == {"deleted": "not.txt"}
        assert c.delete(f"/api/sessions/{s['id']}").status_code == 200
        assert c.get(f"/api/sessions/{s['id']}").status_code == 404


def test_users_are_isolated(tmp_path):
    c, _ = build(tmp_path, [])
    with c:
        s = c.post("/api/sessions", json={}, headers={"X-User": "ali"}).json()
        assert c.get(f"/api/sessions/{s['id']}", headers={"X-User": "veli"}).status_code == 404
        assert c.get("/api/sessions", headers={"X-User": "veli"}).json() == []


def test_api_keys(tmp_path):
    c, _ = build(tmp_path, [], api_keys="ahmet:gizli1,ali:gizli2")
    with c:
        assert c.get("/api/sessions").status_code == 401
        assert c.get("/api/me", headers={"Authorization": "Bearer gizli1"}).json()["user"] == "ahmet"
        assert c.get("/api/me", headers={"X-API-Key": "gizli2"}).json()["user"] == "ali"
        assert c.get("/api/me?key=gizli2").json()["user"] == "ali"
        assert c.get("/api/me", headers={"Authorization": "Bearer yanlis"}).status_code == 401
        assert c.get("/").status_code == 200  # arayüz sayfası açık, veriler korumalı


def test_openai_compat_stream_and_nonstream(tmp_path):
    c, fake = build(tmp_path, [{"content": "Merhaba!"}, {"content": "İkinci"}])
    with c:
        r = c.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "selam"}], "stream": True})
        chunks = sse_events(r.text)
        text = "".join(ch["choices"][0]["delta"].get("content", "") for ch in chunks)
        assert text == "Merhaba!" and chunks[-1]["choices"][0]["finish_reason"] == "stop"
        r = c.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": [{"type": "text", "text": "x"}]}]})
        assert r.json()["choices"][0]["message"]["content"] == "İkinci"
        assert c.get("/v1/models").json()["data"][0]["id"] == "ai-harness"


def test_kb_and_memory_endpoints(tmp_path):
    c, _ = build(tmp_path, [])
    with c:
        r = c.post("/api/kb/docs", files={"file": ("iade.txt", "İade süresi 14 gündür.".encode(), "text/plain")},
                   data={"title": "İade"})
        assert r.status_code == 200 and r.json()["chunks"] == 1
        docs = c.get("/api/kb/docs").json()
        assert docs[0]["title"] == "İade"
        hits = c.post("/api/kb/search", json={"query": "iade süresi"}).json()
        assert hits and hits[0]["title"] == "İade"
        assert c.delete(f"/api/kb/docs/{docs[0]['id']}").status_code == 200
        h = c.app.state.harness
        h.store.add_memory("default", "Kısa cevap ister")
        mem = c.get("/api/memory").json()
        assert mem[0]["text"] == "Kısa cevap ister"
        assert c.delete(f"/api/memory/{mem[0]['id']}").status_code == 200
        assert c.get("/api/skills").json()


def test_empty_message_rejected(tmp_path):
    c, _ = build(tmp_path, [])
    with c:
        s = c.post("/api/sessions", json={}).json()
        assert c.post(f"/api/sessions/{s['id']}/chat", json={"message": "  "}).status_code == 400
