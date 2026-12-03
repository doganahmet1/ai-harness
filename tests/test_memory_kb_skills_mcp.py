"""Hafıza, bilgi bankası (RAG), skills ve MCP istemcisi."""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path

import httpx
import pytest

from app.config import ROOT, Settings
from app.mcp_client import MCPManager
from app.rag import Embedder, KnowledgeBase
from app.storage import Store
from app.tools.base import ToolContext, ToolRegistry
from app.tools.kb import kb_search
from app.tools.memory import forget, memory_section, recall, remember, sensitive_reason
from app.tools.skills import load_skill, load_skills, skills_section


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def store():
    return Store(":memory:")


# ---------------- hafıza ----------------
def test_memory_roundtrip_and_section(store):
    ctx = ToolContext(user_id="ahmet", store=store)
    assert "Kaydedildi" in run(remember("Cevapları kısa ve maddeli ister", ctx))
    assert run(remember("cevapları kısa ve maddeli ister", ctx)) == "Zaten kayıtlı."
    run(remember("SAP Fiori geliştiricisi", ctx))
    assert "Fiori" in run(recall(ctx, "fiori"))
    sec = memory_section(store, "ahmet")
    assert "maddeli" in sec and "Fiori" in sec
    assert memory_section(store, "baskasi") == ""  # kullanıcılar ayrı
    assert "Silindi" in run(forget(ctx, contains="fiori"))
    assert "Fiori" not in memory_section(store, "ahmet")


@pytest.mark.parametrize("text", ["TC kimlik numaram 12345678901", "IBAN TR33 0006 1005 1978 6457 8413 26",
                                  "kart 4111 1111 1111 1111", "şifrem: Gizli123"])
def test_memory_blocks_sensitive(store, text):
    ctx = ToolContext(user_id="u", store=store)
    assert sensitive_reason(text)
    assert "KAYDEDİLMEDİ" in run(remember(text, ctx))
    assert store.memories("u") == []


# ---------------- bilgi bankası ----------------
def fake_embed_transport(dim: int = 16):
    """Kelime torbası benzeri deterministik embedding: ortak kelime -> benzer vektör."""
    def vec(text: str):
        v = [0.0] * dim
        for w in text.lower().split():
            h = int(hashlib.md5(w.strip(".,:;").encode()).hexdigest(), 16)
            v[h % dim] += 1.0
        return v

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        return httpx.Response(200, json={"embeddings": [vec(t) for t in body["input"]]})
    return httpx.MockTransport(handler)


def test_kb_hybrid_search(store):
    cfg = Settings(llm_base_url="http://o:11434/v1", embed_model="bge-m3")
    kb = KnowledgeBase(store, Embedder(cfg, transport=fake_embed_transport()))
    run(kb.add_text("İade süreci: müşteri iade talebini 14 gün içinde iletmelidir. İade formu doldurulur.",
                    "İade Prosedürü"))
    run(kb.add_text("Konteyner gümrük işlemleri: beyanname, konşimento ve fatura gereklidir.", "Gümrük Kılavuzu"))
    info = run(kb.add_text("Yıllık izin talepleri İK portalından en az 7 gün önce yapılır.", "İzin Politikası"))
    assert info["embedded"] and info["chunks"] == 1
    hits = run(kb.search("iade talebi kaç gün içinde", k=2))
    assert hits[0]["title"] == "İade Prosedürü"
    hits = run(kb.search("konşimento", k=1))
    assert hits[0]["title"] == "Gümrük Kılavuzu"


def test_kb_without_embeddings_falls_back_to_bm25(store):
    def down(request):
        return httpx.Response(500)
    cfg = Settings(llm_base_url="http://o:11434/v1")
    kb = KnowledgeBase(store, Embedder(cfg, transport=httpx.MockTransport(down)))
    info = run(kb.add_text("Forklift bakım periyodu 250 çalışma saatidir.", "Bakım"))
    assert info["embedded"] is False
    assert run(kb.search("forklift bakım"))[0]["title"] == "Bakım"


def test_kb_tool(store):
    cfg = Settings(llm_base_url="http://o:11434/v1")
    kb = KnowledgeBase(store, Embedder(cfg, transport=fake_embed_transport()))
    ctx = ToolContext(store=store, state={"kb": kb})
    assert "boş" in run(kb_search("x", ctx))
    run(kb.add_text("Sevkiyat onayı lojistik müdürü tarafından verilir.", "Onay Matrisi"))
    out = run(kb_search("sevkiyat onayı kim verir", ctx))
    assert "Onay Matrisi" in out and "uydurma" in out


# ---------------- skills ----------------
def test_repo_skills_load_and_section():
    skills = load_skills(ROOT / "skills")
    assert {"veri-analizi", "rapor-yazimi", "sap-odata", "is-yazismasi", "web-arastirma", "sunum-hazirlama"} <= set(skills)
    assert all(s.description for s in skills.values())
    sec = skills_section(skills)
    assert "load_skill" in sec and "sap-odata" in sec
    ctx = ToolContext(state={"skills": skills})
    body = run(load_skill("SAP-ODATA", ctx))
    assert "/IWFND/MAINT_SERVICE" in body
    assert "Mevcut" in run(load_skill("yok", ctx))


def test_skill_without_frontmatter(tmp_path):
    (tmp_path / "basit").mkdir()
    (tmp_path / "basit" / "SKILL.md").write_text("Sadece talimat", encoding="utf-8")
    skills = load_skills(tmp_path)
    assert skills["basit"].body == "Sadece talimat"


# ---------------- MCP ----------------
def test_mcp_stdio_client(tmp_path):
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({"servers": {
        "fake": {"command": sys.executable, "args": [str(Path(__file__).parent / "fixtures" / "fake_mcp_server.py")]},
        "bozuk": {"command": "olmayan-komut-xyz", "args": []},
        "kapali": {"command": "x", "enabled": False},
    }}), encoding="utf-8")

    async def scenario():
        m = MCPManager()
        await m.start_from_config(cfg)
        reg = ToolRegistry()
        names = m.register_tools(reg)
        try:
            assert set(names) == {"fake__echo", "fake__add"}
            assert await reg.run("fake__echo", {"text": "merhaba"}) == "merhaba"
            assert await reg.run("fake__add", {"a": 2, "b": 3}) == "5"
            st = m.status()
            assert "bozuk" in st["errors"] and "kapali" not in st["errors"] and "fake" in st["servers"]
        finally:
            await m.close()
    run(scenario())
