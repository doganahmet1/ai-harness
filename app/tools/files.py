"""Çalışma alanı dosya araçları: list_files, read_file, write_file."""
from __future__ import annotations

from ..readers import ReadError, read_document
from ..workspace import WorkspaceError, human_size, list_files as ws_list, safe_path
from .base import Tool, ToolContext

MAX_WRITE = 2_000_000
WRITABLE_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".html", ".xml", ".py", ".sql", ".yaml", ".yml", ".abap", ".js", ".ts", ".css"}


def _ws(ctx: ToolContext):
    if ctx.workspace is None:
        raise WorkspaceError("Bu oturumda çalışma alanı yok")
    return ctx.workspace


async def list_files(ctx: ToolContext) -> str:
    files = ws_list(_ws(ctx))
    if not files:
        return "Çalışma alanında dosya yok."
    return "Çalışma alanındaki dosyalar:\n" + "\n".join(f"- {f['path']} ({human_size(f['size'])})" for f in files)


async def read_file(path: str, ctx: ToolContext, page_start: int = 1, page_end: int = 0, sheet: str = "",
                    max_chars: int = 12000) -> str:
    p = safe_path(_ws(ctx), path)
    if not p.exists():
        names = ", ".join(f["path"] for f in ws_list(_ws(ctx))[:20]) or "(boş)"
        return f"HATA: '{path}' bulunamadı. Mevcut dosyalar: {names}"
    try:
        text = read_document(p, page_start=int(page_start or 1), page_end=int(page_end) or None, sheet=sheet or None)
    except ReadError as e:
        return f"HATA: {e}"
    max_chars = max(1000, min(int(max_chars or 12000), 40000))
    if len(text) > max_chars:
        return text[:max_chars] + f"\n...[kısaltıldı: toplam {len(text)} karakter. PDF ise page_start/page_end ile devam et.]"
    return text


async def write_file(path: str, content: str, ctx: ToolContext) -> str:
    p = safe_path(_ws(ctx), path)
    if p.suffix.lower() not in WRITABLE_EXT:
        return (f"HATA: write_file sadece metin dosyaları yazar ({', '.join(sorted(WRITABLE_EXT))}). "
                "Word/Excel/PDF/PowerPoint için run_python kullan.")
    data = content.encode("utf-8")
    if len(data) > MAX_WRITE:
        return "HATA: içerik çok büyük"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    rel = p.relative_to(_ws(ctx).resolve())
    ctx.emit({"type": "file", "path": str(rel), "size": len(data)})
    return f"Yazıldı: {rel} ({human_size(len(data))})"


list_files_tool = Tool(
    name="list_files",
    description="Kullanıcının yüklediği ve senin ürettiğin, çalışma alanındaki dosyaları listeler.",
    parameters={"type": "object", "properties": {}, "required": []},
    fn=list_files, needs_ctx=True,
)

read_file_tool = Tool(
    name="read_file",
    description=("Çalışma alanındaki bir dosyayı okur: PDF, Word (docx), Excel (xlsx), CSV, PowerPoint (pptx), metin/kod. "
                 "Büyük PDF'lerde page_start/page_end kullan. Excel'de sheet ile sayfa seç. Analiz için run_python kullan."),
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Dosya yolu (list_files çıktısındaki gibi)"},
            "page_start": {"type": "integer", "description": "PDF başlangıç sayfası (1'den)"},
            "page_end": {"type": "integer", "description": "PDF bitiş sayfası"},
            "sheet": {"type": "string", "description": "Excel sayfa adı"},
            "max_chars": {"type": "integer", "description": "En fazla karakter (varsayılan 12000)"},
        },
        "required": ["path"],
    },
    fn=read_file, needs_ctx=True,
)

write_file_tool = Tool(
    name="write_file",
    description="Çalışma alanına metin dosyası yazar (md, txt, csv, json, html, py, sql...). Kullanıcı dosyayı indirebilir.",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Dosya adı, örn. rapor.md"},
            "content": {"type": "string", "description": "Dosya içeriği"},
        },
        "required": ["path", "content"],
    },
    fn=write_file, needs_ctx=True,
)
