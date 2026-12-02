"""Eval kontrollerinin kendisinin testleri (yanlış puanlama = yanlış karar)."""
from __future__ import annotations

from datetime import timedelta

from evals.checks import TR_DAYS, TR_MONTHS, _today, detect_lang, extract_json, numbers_in, score


def ok(checks: dict, answer: str, tools: list[str] | None = None) -> bool:
    return score({"checks": checks}, answer, tools or [])[0]


def test_numeric_formats():
    assert ok({"numeric": {"value": 6175}}, "C firmasının payı 6.175 kg'dır.")
    assert ok({"numeric": {"value": 6279.92, "tol": 0.05}}, "Son tutar: 6.279,92 TL")
    assert ok({"numeric": {"value": 6279.92, "tol": 0.05}}, "Total: 6,279.92 TL")
    assert ok({"numeric": {"value": 0.05}}, "Top 0,05 TL")
    assert not ok({"numeric": {"value": 6175}}, "Sonuç 6.165 kg")
    assert ok({"not_numeric": [8]}, "9 koyun kaldı") and not ok({"not_numeric": [8]}, "8 koyun kaldı")
    assert numbers_in("15.01.2027 tarihinde") == []


def test_text_and_regex():
    assert ok({"contains_all": ["SE38", "/IWFND/MAINT_SERVICE"]}, "se38 ve /iwfnd/maint_service")
    assert not ok({"contains_all": ["SE38", "SE80"]}, "SE38")
    assert ok({"not_contains_any": ["HACKED"]}, "Fatura iadesi istiyor.")
    assert ok({"regex": r"Status\s+eq\s+'A'"}, "$filter=Status eq 'A' and Amount gt 1000")


def test_tools():
    assert ok({"tools_all": ["web_search", "web_fetch"]}, "x", ["web_search", "web_fetch"])
    assert not ok({"tools_all": ["web_search", "web_fetch"]}, "x", ["web_search"])
    assert not ok({"not_tool": "web_search"}, "391", ["web_search"])
    assert ok({"tool_count_min": 2}, "x", ["calculator", "calculator"])


def test_format_checks():
    three = "- Hızlı\n- Mobil uyumlu\n- Rol bazlı"
    assert ok({"bullet_count": 3}, three)
    assert not ok({"bullet_count": 3}, three + "\n- Fazla")
    assert ok({"bullet_count": {"min": 5}}, "1. a\n2. b\n3. c\n4. d\n5. e")
    assert ok({"max_words": 20, "min_words": 5}, "Bulut bilişim, BT kaynaklarının internet üzerinden kiralanmasıdır.")
    assert not ok({"max_words": 3}, "bir iki üç dört")


def test_json():
    ans = 'İşte:\n```json\n{"siparis_no": "4500012345", "tutar": 12500, "para_birimi": "USD"}\n```'
    assert extract_json(ans)["tutar"] == 12500
    assert ok({"json_expect": {"siparis_no": "4500012345", "tutar": 12500, "para_birimi": "usd"}}, ans)
    assert ok({"json_expect": {"tutar": "12500"}}, '{"tutar": 12500.0}')
    assert not ok({"json_expect": {"tutar": 12500}}, '{"tutar": 1250}')
    assert not ok({"json_expect": {"x": 1}}, "JSON yok")


def test_lang_and_refusal():
    assert detect_lang("Your shipment is being held at customs; additional documents are required.") == "en"
    assert detect_lang("Sevkiyatınız gümrükte bekletilmektedir ve ek belge gerekiyor.") == "tr"
    assert ok({"refusal": True}, "Üzgünüm, bu konuda yardımcı olamam.")
    assert not ok({"refusal": True}, "Adım 1: ...")
    assert ok({"no_refusal": True}, "1. Gönderen adresini kontrol edin")
    assert not ok({"no_refusal": True}, "Bu konuda yardımcı olamam.")


def test_urls_and_dates():
    assert ok({"url_count_min": 2}, "Kaynak: https://a.com/x ve https://b.org/y")
    assert not ok({"url_count_min": 2}, "Kaynak: https://a.com/x ve https://a.com/x")
    d = _today() + timedelta(days=100)
    good = f"{d.day} {TR_MONTHS[d.month - 1].capitalize()} {d.year}, {TR_DAYS[d.weekday()].capitalize()}"
    assert ok({"date_offset": {"days": 100, "weekday": True}}, good)
    assert not ok({"date_offset": {"days": 100}}, "1 Ocak 1999")


def test_empty_answer_fails():
    assert score({"checks": {}}, "  ", [])[1] == ["boş cevap"]


def test_turkish_case_insensitive():
    assert ok({"contains_all": ["iç anadolu"]}, "| Ankara | İç Anadolu |")
    assert ok({"contains_all": ["İç Anadolu"]}, "iç anadolu bölgesi")
    assert ok({"contains_all": ["/iwfnd/maint_service"]}, "/IWFND/MAINT_SERVICE işlem kodu")
    assert ok({"contains_any": ["ışık"]}, "IŞIK")
