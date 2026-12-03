"""Bağlam yönetimi: uzun konuşmaları modelin bağlamına sığdırmak için eski kısmı özetler.

Tahmini token = karakter / 3.5 (Türkçe için kaba ama yeterli). Sınır aşılırsa son `keep_recent` mesaj
korunur, öncesi modelle özetlenir. Özet, oturumda saklanır (service katmanı) ve sonraki isteklerde yeniden kullanılır.
"""
from __future__ import annotations

from typing import Any

SUMMARY_PREFIX = "[Önceki konuşmanın özeti]"
SUMMARY_ACK = "Anladım, bu özete göre devam ediyorum."
SUMMARIZE_PROMPT = (
    "Aşağıda bir kullanıcı ile asistan arasındaki konuşmanın eski bir bölümü var. Sonraki cevaplar için gereken her "
    "önemli bilgiyi koruyarak Türkçe, madde madde özetle: kullanıcının amacı ve tercihleri, verilen kararlar, "
    "sayılar/tutarlar/tarihler, dosya adları, yapılan işlemler ve sonuçları, açık kalan işler. En fazla 250 kelime. "
    "Yorum ekleme.\n\n"
)


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    chars = 0
    for m in messages:
        chars += len(m.get("content") or "") + 8
        for tc in m.get("tool_calls") or []:
            chars += len(str(tc.get("function", {}).get("arguments", "")))
    return int(chars / 3.5)


def _render(messages: list[dict[str, Any]], limit: int = 24000) -> str:
    lines = []
    for m in messages:
        role = {"user": "Kullanıcı", "assistant": "Asistan", "tool": "Araç"}.get(m.get("role", ""), m.get("role", ""))
        content = (m.get("content") or "").strip()
        if len(content) > 2000:
            content = content[:1200] + " ...[kısaltıldı]... " + content[-600:]
        lines.append(f"{role}: {content}")
    text = "\n".join(lines)
    return text[-limit:]


def summary_messages(summary: str) -> list[dict[str, Any]]:
    return [{"role": "user", "content": f"{SUMMARY_PREFIX}\n{summary}"}, {"role": "assistant", "content": SUMMARY_ACK}]


class Compactor:
    def __init__(self, max_tokens: int = 12000, keep_recent: int = 6):
        self.max_tokens = max_tokens
        self.keep_recent = max(2, keep_recent)

    async def maybe_compact(self, history: list[dict[str, Any]], llm) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        if estimate_tokens(history) <= self.max_tokens or len(history) <= self.keep_recent + 1:
            return history, None
        cut = len(history) - self.keep_recent
        while cut > 0 and history[cut].get("role") != "user":  # korunan kısım kullanıcı mesajıyla başlasın
            cut -= 1
        if cut <= 0:
            return history, None
        old, recent = history[:cut], history[cut:]
        try:
            msg = await llm.chat([{"role": "user", "content": SUMMARIZE_PROMPT + _render(old)}], max_tokens=900, think=False)
            summary = (msg.get("content") or "").strip()
        except Exception:
            summary = ""
        if not summary:  # özet alınamazsa en azından eski kısmı at (bağlam taşmasından iyidir)
            summary = "(Eski mesajlar bağlam sınırı nedeniyle çıkarıldı; özet oluşturulamadı.)"
        new = summary_messages(summary) + recent
        return new, {"removed": len(old), "summary": summary, "tokens_before": estimate_tokens(history),
                     "tokens_after": estimate_tokens(new)}
