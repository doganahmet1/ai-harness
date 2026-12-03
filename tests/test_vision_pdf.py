"""Görsel analiz aracı ve web_fetch PDF desteği."""
from __future__ import annotations

import asyncio
import io
import json

import httpx

from app.config import Settings
from app.llm import LLMClient
from app.tools.base import ToolContext
from app.tools.vision import analyze_image
from app.tools.web import _pdf_text
from app.workspace import workspace_dir


def run(coro):
    return asyncio.run(coro)


def test_analyze_image_sends_base64_to_vision_model(tmp_path):
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "Konteyner no: MSCU1234567"}})

    cfg = Settings(llm_base_url="http://o:11434/v1", vision_model="qwen3-vl:8b-instruct")
    ws = workspace_dir(tmp_path, "u", "s")
    (ws / "foto.jpg").write_bytes(b"\xff\xd8\xff fake jpeg")
    ctx = ToolContext(workspace=ws, cfg=cfg, llm=LLMClient(cfg), state={"http_transport": httpx.MockTransport(handler)})
    out = run(analyze_image("foto.jpg", "Konteyner numarası ne?", ctx))
    assert "MSCU1234567" in out
    assert seen["model"] == "qwen3-vl:8b-instruct" and seen["messages"][0]["images"]
    assert "Konteyner numarası ne?" in seen["messages"][0]["content"]


def test_analyze_image_disabled_and_bad_type(tmp_path):
    ws = workspace_dir(tmp_path, "u", "s")
    (ws / "a.docx").write_bytes(b"x")
    assert "VISION_MODEL" in run(analyze_image("a.png", "?", ToolContext(workspace=ws, cfg=Settings(vision_model=""))))
    ctx = ToolContext(workspace=ws, cfg=Settings(vision_model="v"))
    assert "desteklenmeyen" in run(analyze_image("a.docx", "?", ctx))


def test_pdf_text_from_bytes():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 750, "Mevzuat madde 5: teslim suresi 30 gun")
    c.showPage()
    c.save()
    out = _pdf_text(buf.getvalue(), "https://ornek.gov.tr/x.pdf", 5000)
    assert "PDF (1 sayfa)" in out and "30 gun" in out
