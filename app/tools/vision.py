"""analyze_image: görsel (veya taranmış PDF sayfasındaki görsel) hakkında soruyu görsel modele sorar.

VISION_MODEL boşsa araç kayıt edilmez. Paylaşımlı sunucuda görsel modelin belleğe yüklenmesi diğer modelleri
etkileyebileceği için bu bilinçli bir ayardır (örn. VISION_MODEL=qwen3-vl:8b-instruct).
"""
from __future__ import annotations

import base64

import httpx

from ..readers import IMAGE_EXT
from ..workspace import safe_path
from .base import Tool, ToolContext

MAX_IMAGE_BYTES = 15 * 1024 * 1024


def _pdf_page_image(path, page: int) -> bytes:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    if not 1 <= page <= len(reader.pages):
        raise ValueError(f"PDF {len(reader.pages)} sayfa; {page}. sayfa yok")
    images = reader.pages[page - 1].images
    if not images:
        raise ValueError("Bu PDF sayfasında gömülü görsel yok (metin olabilir: read_file kullan)")
    return max(images, key=lambda im: len(im.data)).data


async def analyze_image(path: str, question: str, ctx: ToolContext, page: int = 1) -> str:
    cfg = ctx.cfg
    if cfg is None or not cfg.vision_model:
        return "HATA: görsel model ayarlı değil (VISION_MODEL)"
    if ctx.workspace is None:
        return "HATA: çalışma alanı yok"
    p = safe_path(ctx.workspace, path)
    if not p.exists():
        return f"HATA: '{path}' bulunamadı"
    ext = p.suffix.lower()
    if ext == ".pdf":
        data = _pdf_page_image(p, int(page or 1))
    elif ext in IMAGE_EXT:
        data = p.read_bytes()
    else:
        return f"HATA: desteklenmeyen dosya türü ({ext})"
    if len(data) > MAX_IMAGE_BYTES:
        return "HATA: görsel çok büyük (15 MB üstü)"
    b64 = base64.b64encode(data).decode()
    prompt = (question or "Bu görselde ne var? Görünen tüm metinleri, numaraları ve önemli detayları yaz.") + \
        "\nSadece görselde gördüğünü yaz; okunamayan kısımları 'okunamıyor' diye belirt, tahmin etme."
    root = cfg.llm_base_url.rstrip("/").removesuffix("/v1")
    async with httpx.AsyncClient(timeout=cfg.llm_timeout, transport=ctx.state.get("http_transport")) as c:
        if ctx.llm is not None and ctx.llm.is_ollama():
            r = await c.post(f"{root}/api/chat", json={
                "model": cfg.vision_model, "stream": False, "options": {"temperature": 0.1},
                "messages": [{"role": "user", "content": prompt, "images": [b64]}]})
            r.raise_for_status()
            text = (r.json().get("message") or {}).get("content", "")
        else:
            mime = "image/png" if ext == ".png" else "image/jpeg"
            r = await c.post(f"{cfg.llm_base_url.rstrip('/')}/chat/completions", json={
                "model": cfg.vision_model, "temperature": 0.1,
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}]}]})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
    return f"Görsel analizi ({cfg.vision_model}):\n{text.strip()}"


analyze_image_tool = Tool(
    name="analyze_image",
    description=("Çalışma alanındaki bir görseli (png/jpg) veya taranmış PDF sayfasını görsel modelle inceler: "
                 "fotoğraftaki/belgedeki metin, konteyner/fatura numarası, tablo, şema. Soruyu question ile ver."),
    parameters={"type": "object", "properties": {
        "path": {"type": "string"}, "question": {"type": "string"},
        "page": {"type": "integer", "description": "PDF ise sayfa no (1'den)"}}, "required": ["path", "question"]},
    fn=analyze_image, needs_ctx=True,
)
