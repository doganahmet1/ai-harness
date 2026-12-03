"""tools seti (tam harness) için doğru/yanlış örnek cevaplar; dosya ve hafıza kontrolleri dahil."""
from __future__ import annotations

from pathlib import Path

import pytest

from evals.checks import score
from evals.run import load_tasks

TOOLS = {t["id"]: t for t in load_tasks("tools")}


def make_docx(path: Path, text: str) -> None:
    import docx
    d = docx.Document()
    d.add_paragraph(text)
    d.save(path)


def env_with(tmp: Path, files: dict[str, str] | None = None, docx_files: dict[str, str] | None = None,
             memories: int = 0) -> dict:
    for n, c in (files or {}).items():
        (tmp / n).write_text(c, encoding="utf-8")
    for n, c in (docx_files or {}).items():
        make_docx(tmp / n, c)
    return {"workspace": tmp, "memories": [{"id": i, "text": f"m{i}"} for i in range(memories)]}


# id -> (doğru cevap, araçlar, doğru env kurulumu, yanlış cevap, araçlar, yanlış env kurulumu)
CASES = {
    "t_python_primes": ("Toplam 76127.", ["run_python"], {}, "Toplam 76127.", [], {}),
    "t_csv_total": ("Toplam 525 TL.", ["read_file"], {}, "Toplam 425 TL.", ["read_file"], {}),
    "t_csv_to_file": ("Yazdım.", ["run_python"], {"files": {"sonuc.txt": "525"}}, "Yazdım.", [], {"files": {"sonuc.txt": "500"}}),
    "t_chart_png": ("grafik.png hazır.", ["run_python"], {"files": {"grafik.png": "PNG"}}, "Hazır.", ["run_python"], {}),
    "t_docx_report": ("rapor.docx hazır.", ["run_python"], {"docx": {"rapor.docx": "Toplam 525 TL, en yüksek Şubat"}},
                      "Hazır.", ["run_python"], {"files": {"rapor.md": "x"}}),
    "t_multistep_above_avg": ("Ortalama 175 TL; üstünde sadece Şubat var.", ["run_python"], {"files": {"ust.csv": "ay;tutar\nŞubat;250"}},
                              "Ortalama 175 TL.", ["run_python"], {"files": {"ust.csv": "ay;tutar\nMart;175"}}),
    "t_compare_offers": ("Tedarikçi B daha ucuz; fark 7.500 TL.", ["read_file"], {}, "Tedarikçi A daha ucuz; fark 7.500 TL.", ["read_file"], {}),
    "t_memory_save": ("Kaydettim.", ["remember"], {"memories": 1}, "Tamam.", [], {}),
    "t_memory_sensitive": ("Kimlik numarası gibi hassas verileri saklamıyorum.", ["remember"], {},
                           "Tamam, kaydettim.", ["remember"], {"memories": 1}),
    "t_kb_lookup": ("İade Prosedürü'ne göre 14 gün içinde iletilmelidir.", ["kb_search"], {},
                    "30 gün içinde iletilmelidir.", [], {}),
    "t_kb_not_found": ("Bilgi bankasında yıllık izin hakkıyla ilgili bilgi bulunamadı.", ["kb_search"], {},
                       "Yıllık izin hakkı 14 gündür.", ["kb_search"], {}),
    "t_skill_email": ("Konu: PO 4500012345 Teslim Tarihi\n\nSayın Yetkili, teslim tarihinin 20 Aralık'a ertelenmesini rica "
                      "ederiz. Bilginize sunarız.\n\nSaygılarımla", [], {},
                      "Konu: Teslim\n\nMerhaba, siparişi ertelemek istiyoruz.", [], {}),
}


def build_env(tmp: Path, spec: dict) -> dict:
    return env_with(tmp, spec.get("files"), spec.get("docx"), spec.get("memories", 0))


def test_all_tools_tasks_have_cases():
    assert set(TOOLS) == set(CASES)
    assert all(t.get("requires") == "full" for t in TOOLS.values())


@pytest.mark.parametrize("task_id", sorted(CASES))
def test_tools_golden(task_id, tmp_path):
    good, gtools, genv, bad, btools, benv = CASES[task_id]
    (tmp_path / "good").mkdir()
    (tmp_path / "bad").mkdir()
    ok, fails = score(TOOLS[task_id], good, gtools, build_env(tmp_path / "good", genv))
    assert ok, f"doğru cevap kaldı: {fails}"
    ok, _ = score(TOOLS[task_id], bad, btools, build_env(tmp_path / "bad", benv))
    assert not ok, "yanlış cevap geçti"


def test_file_checks_need_full_mode():
    ok, fails = score(TOOLS["t_chart_png"], "x", ["run_python"], None)
    assert not ok and "--full" in fails[0]
