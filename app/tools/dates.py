"""date_calc: tarih aritmetiği (küçük modeller gün saymada sık hata yapar).

İşlemler:
  add      — tarihe gün/hafta/ay/yıl ekle (negatif = çıkar)
  diff     — iki tarih arası gün farkı (ve iş günü)
  weekday  — tarihin haftanın hangi günü olduğu
Tarih boşsa bugün (Europe/Istanbul). Kabul edilen biçimler: 2026-12-03, 03.12.2026, 3/12/2026, "bugün", "yarın".
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .base import Tool

TR_DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
TR_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def today() -> date:
    return datetime.now(ZoneInfo("Europe/Istanbul")).date()


def parse_date(s: str | None) -> date:
    s = (s or "").strip().lower()
    if s in ("", "bugün", "bugun", "today", "now", "şimdi"):
        return today()
    if s in ("yarın", "yarin", "tomorrow"):
        return today() + timedelta(days=1)
    if s in ("dün", "dun", "yesterday"):
        return today() - timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})", s)
    if m:
        months = [x.lower() for x in TR_MONTHS]
        if m[2] in months:
            return date(int(m[3]), months.index(m[2]) + 1, int(m[1]))
    raise ValueError(f"tarih anlaşılamadı: {s!r} (örn. 2026-12-03 veya 03.12.2026)")


def fmt(d: date) -> str:
    return f"{d.day} {TR_MONTHS[d.month - 1]} {d.year} {TR_DAYS[d.weekday()]} ({d.isoformat()})"


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def business_days(a: date, b: date) -> int:
    if b < a:
        a, b = b, a
    n, cur = 0, a
    while cur < b:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            n += 1
    return n


async def date_calc(operation: str, date_value: str = "", days: int = 0, weeks: int = 0, months: int = 0,
                    years: int = 0, end_date: str = "") -> str:
    op = (operation or "").lower().strip()
    d = parse_date(date_value)
    if op == "add":
        r = add_months(d, int(months) + 12 * int(years)) + timedelta(days=int(days) + 7 * int(weeks))
        parts = [f"{v} {u}" for v, u in ((days, "gün"), (weeks, "hafta"), (months, "ay"), (years, "yıl")) if v]
        return f"{fmt(d)} + {', '.join(parts) or '0 gün'} = {fmt(r)}"
    if op == "diff":
        e = parse_date(end_date)
        delta = (e - d).days
        return (f"{fmt(d)} → {fmt(e)}: {delta} gün ({abs(delta) // 7} hafta {abs(delta) % 7} gün), "
                f"{business_days(d, e)} iş günü (hafta sonları hariç, resmi tatiller dahil değil)")
    if op == "weekday":
        return fmt(d)
    return "HATA: operation 'add', 'diff' veya 'weekday' olmalı"


date_calc_tool = Tool(
    name="date_calc",
    description=("Tarih hesaplar: 'add' (bir tarihe gün/hafta/ay/yıl ekle veya çıkar), 'diff' (iki tarih arası gün ve iş "
                 "günü), 'weekday' (haftanın günü). Tarih boşsa bugün. Gün saymayı kafadan yapma, bunu kullan."),
    parameters={
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["add", "diff", "weekday"]},
            "date_value": {"type": "string", "description": "Başlangıç tarihi (boş = bugün), örn. 2026-12-03"},
            "days": {"type": "integer"}, "weeks": {"type": "integer"},
            "months": {"type": "integer"}, "years": {"type": "integer"},
            "end_date": {"type": "string", "description": "diff için bitiş tarihi"},
        },
        "required": ["operation"],
    },
    fn=date_calc,
)
