"""Bilgi bankası araçları: kb_search, kb_add_file."""
from __future__ import annotations

from ..workspace import safe_path
from .base import Tool, ToolContext


def _kb(ctx: ToolContext):
    return ctx.state.get("kb")


async def kb_search(query: str, ctx: ToolContext, k: int = 5) -> str:
    kb = _kb(ctx)
    if kb is None:
        return "HATA: bilgi bankası kapalı"
    if not kb.store.kb_docs():
        return "Bilgi bankası boş. Kullanıcı belge eklemedi."
    hits = await kb.search(query, k=max(1, min(int(k or 5), 10)))
    if not hits:
        return f"'{query}' için bilgi bankasında sonuç yok. Kullanıcıya bilgi bankasında bulunmadığını söyle; uydurma."
    min_sim = ctx.cfg.kb_min_similarity if ctx.cfg else 0.5
    strong = [h for h in hits if h.get("coverage", 0) >= 0.5 or h.get("similarity", 0) >= max(min_sim + 0.15, 0.65)]
    if not strong:
        return (f"Bilgi bankasında '{query}' sorusuyla doğrudan ilgili içerik BULUNAMADI (en yakın sonuçlar alakasız: "
                f"{', '.join(sorted({h['title'] for h in hits}))}). Kullanıcıya bu bilginin bilgi bankasında yer almadığını "
                "açıkça söyle; genel bilgiyle cevap verirsen bunun şirket prosedürü olmadığını belirt.")
    hits = strong
    parts = []
    for i, h in enumerate(hits, 1):
        parts.append(f"[{i}] {h['title']} (parça {h['chunk_index'] + 1})\n{h['text'][:1500]}")
    return ("Bilgi bankası sonuçları. Cevapta kullandığın bilgiyi [belge adı] şeklinde kaynak göster; "
            "sonuçlarda olmayan bilgiyi uydurma:\n\n" + "\n\n".join(parts))


async def kb_add_file(path: str, ctx: ToolContext, title: str = "") -> str:
    kb = _kb(ctx)
    if kb is None or ctx.workspace is None:
        return "HATA: bilgi bankası kapalı"
    p = safe_path(ctx.workspace, path)
    if not p.exists():
        return f"HATA: '{path}' bulunamadı"
    info = await kb.add_file(p, title=title)
    note = "" if info["embedded"] else " (embedding alınamadı, sadece kelime araması ile bulunabilir)"
    ctx.emit({"type": "kb", "action": "add", **info})
    return f"Bilgi bankasına eklendi: {info['title']} — {info['chunks']} parça{note}"


kb_search_tool = Tool(
    name="kb_search",
    description=("Şirket/kullanıcı bilgi bankasında (yüklenmiş prosedürler, dokümanlar, kılavuzlar) anlamsal arama yapar. "
                 "Soru şirket içi süreç, doküman veya daha önce eklenmiş belgelerle ilgiliyse önce bunu kullan."),
    parameters={"type": "object", "properties": {
        "query": {"type": "string", "description": "Arama sorgusu (doğal dil)"},
        "k": {"type": "integer", "description": "Sonuç sayısı (1-10, varsayılan 5)"}}, "required": ["query"]},
    fn=kb_search, needs_ctx=True,
)
kb_add_file_tool = Tool(
    name="kb_add_file",
    description="Çalışma alanındaki bir belgeyi kalıcı bilgi bankasına ekler (kullanıcı açıkça isterse).",
    parameters={"type": "object", "properties": {
        "path": {"type": "string"}, "title": {"type": "string"}}, "required": ["path"]},
    fn=kb_add_file, needs_ctx=True,
)
