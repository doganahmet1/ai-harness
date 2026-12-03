"""Kullanıcı hafızası: kalıcı tercihler ve bilgiler (remember / recall / forget).

Hassas veriler (TC kimlik, IBAN, kart numarası, şifre) kaydedilmez.
Kayıtlı hafıza her konuşmada system prompt'a kısa bir bölüm olarak eklenir (memory_section).
"""
from __future__ import annotations

import re

from .base import Tool, ToolContext

MAX_ITEMS = 200
MAX_LEN = 500
SENSITIVE = [
    (re.compile(r"\b[1-9]\d{10}\b"), "TC kimlik numarası"),
    (re.compile(r"\bTR\s?\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.IGNORECASE), "IBAN"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "kart/hesap numarası"),
    (re.compile(r"(şifre|parola|password|passwd|api[_ -]?key|token)\s*[:=]?\s*\S+", re.IGNORECASE), "şifre/anahtar"),
]


def sensitive_reason(text: str) -> str | None:
    for rx, label in SENSITIVE:
        if rx.search(text):
            return label
    return None


def memory_section(store, user_id: str, limit: int = 30) -> str:
    if store is None:
        return ""
    items = store.memories(user_id)[-limit:]
    if not items:
        return ""
    lines = "\n".join(f"- [{m['id']}] {m['text']}" for m in items)
    return ("## Kullanıcı hakkında kayıtlı bilgiler (hafıza)\n"
            "Yalnızca soruyla ilgiliyse kullan; ilgisizse bahsetme.\n" + lines)


async def remember(text: str, ctx: ToolContext) -> str:
    if ctx.store is None:
        return "HATA: hafıza kapalı"
    text = " ".join(text.split())[:MAX_LEN]
    if not text:
        return "HATA: boş metin"
    reason = sensitive_reason(text)
    if reason:
        return f"KAYDEDİLMEDİ: metin hassas veri içeriyor ({reason}). Kullanıcıya bunun güvenlik nedeniyle saklanmadığını söyle."
    existing = ctx.store.memories(ctx.user_id)
    if any(m["text"].lower() == text.lower() for m in existing):
        return "Zaten kayıtlı."
    if len(existing) >= MAX_ITEMS:
        return f"HATA: hafıza dolu ({MAX_ITEMS}). Önce eski kayıtları forget ile sil."
    mid = ctx.store.add_memory(ctx.user_id, text)
    ctx.emit({"type": "memory", "action": "add", "id": mid, "text": text})
    return f"Kaydedildi [{mid}]: {text}"


async def recall(ctx: ToolContext, query: str = "") -> str:
    if ctx.store is None:
        return "HATA: hafıza kapalı"
    items = ctx.store.memories(ctx.user_id)
    if query:
        q = query.lower()
        items = [m for m in items if any(w in m["text"].lower() for w in q.split())]
    if not items:
        return "Kayıtlı bilgi yok."
    return "\n".join(f"[{m['id']}] {m['text']}" for m in items[-50:])


async def forget(ctx: ToolContext, memory_id: int = 0, contains: str = "") -> str:
    if ctx.store is None:
        return "HATA: hafıza kapalı"
    removed = []
    for m in ctx.store.memories(ctx.user_id):
        if (memory_id and m["id"] == int(memory_id)) or (contains and contains.lower() in m["text"].lower()):
            ctx.store.delete_memory(ctx.user_id, m["id"])
            removed.append(m["id"])
    if not removed:
        return "Eşleşen kayıt bulunamadı."
    ctx.emit({"type": "memory", "action": "delete", "ids": removed})
    return f"Silindi: {removed}"


remember_tool = Tool(
    name="remember",
    description=("Kullanıcı açıkça 'hatırla/kaydet' dediğinde veya kalıcı bir tercih belirttiğinde (dil, format, rolü, "
                 "projesi) kısa bir bilgi olarak kaydeder. Şifre, kimlik/IBAN/kart numarası ASLA kaydedilmez."),
    parameters={"type": "object", "properties": {"text": {"type": "string", "description": "Kısa, tek bir bilgi"}},
                "required": ["text"]},
    fn=remember, needs_ctx=True,
)
recall_tool = Tool(
    name="recall",
    description="Kullanıcı hakkında kayıtlı bilgileri listeler veya arar.",
    parameters={"type": "object", "properties": {"query": {"type": "string"}}, "required": []},
    fn=recall, needs_ctx=True,
)
forget_tool = Tool(
    name="forget",
    description="Kullanıcı isteyince kayıtlı bir bilgiyi siler (id ile veya içerdiği metinle).",
    parameters={"type": "object", "properties": {"memory_id": {"type": "integer"}, "contains": {"type": "string"}},
                "required": []},
    fn=forget, needs_ctx=True,
)
