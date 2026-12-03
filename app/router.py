"""Basit istek yönlendirme: düşünme modu gereksinimi ve görsel içerik tespiti.

Ölçüm (qwen3:8b): düşünme kapalıyken 4,7x hızlı ve basit görevlerde skor aynı. Düşünme yalnızca
çok adımlı mantık/matematik/planlama sorularında açılır (LLM_THINK=auto).
"""
from __future__ import annotations

import re

REASONING_RE = re.compile(
    r"(kanıtla|ispatla|adım adım|neden.*çünkü|hangisi doğru|bulmaca|mantık|denklem|olasılı[kğ]|ihtimal|kombinasyon|permütasyon|"
    r"optimize|en (az|fazla|kısa|uzun|erken|geç)|kaç (gün|saat|yıl|yaş|palet|adet|kg)|algoritma|karmaşıklığı|"
    r"debug|hata ayıkla|neden çalışmıyor|stratej|planla|kıyasla|karşılaştır|"
    r"prove|step by step|puzzle|probability|optimi[sz]e|algorithm|complexity|why does)",
    re.IGNORECASE,
)
MATH_RE = re.compile(r"\d+\s*[-+*/×÷^%]\s*\d+.*\d+\s*[-+*/×÷^%]\s*\d+")
# Sözel problem: en az iki sayı + soru kalıbı (koyun/palet/yaş tuzakları burada yakalanır)
QUESTION_RE = re.compile(r"(kaç|ne kadar|hangisi|kaçta|kaçıncı|how many|how much|what is the)", re.IGNORECASE)
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def needs_reasoning(text: str) -> bool:
    """Soru düşünme modundan fayda görecek kadar karmaşık mı?"""
    if not text:
        return False
    if REASONING_RE.search(text) or MATH_RE.search(text):
        return True
    if QUESTION_RE.search(text) and len(NUM_RE.findall(text)) >= 2 and len(text) > 60:
        return True
    # Uzun ve çok cümleli problem tanımları
    return len(text) > 600 and text.count("?") + text.count(".") >= 6


def decide_think(mode: str, text: str) -> bool | None:
    """LLM_THINK değerine göre bu çağrı için think bayrağı (None = modelin varsayılanı)."""
    if mode == "on":
        return True
    if mode == "off":
        return False
    if mode == "auto":
        return needs_reasoning(text)
    return None
