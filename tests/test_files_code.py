"""Çalışma alanı, belge okuyucular, dosya araçları, kod sandbox'ı (local arka uç) ve plan aracı."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.config import Settings
from app.readers import chunk_text, read_document
from app.tools.base import ToolContext
from app.tools.code import docker_cmd, run_python
from app.tools.files import list_files, read_file, write_file
from app.tools.plan import update_plan
from app.workspace import WorkspaceError, safe_filename, safe_path, workspace_dir


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def ctx(tmp_path: Path) -> ToolContext:
    cfg = Settings(data_dir=tmp_path, sandbox_backend="local", sandbox_timeout=20)
    ws = workspace_dir(tmp_path, "ahmet", "s1")
    return ToolContext(user_id="ahmet", session_id="s1", workspace=ws, cfg=cfg)


def make_docs(ws: Path) -> None:
    import docx
    import openpyxl
    from reportlab.pdfgen import canvas
    d = docx.Document()
    d.add_paragraph("Teslimat raporu: 120 palet sevk edildi.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "Liman", "Adet", "Mersin", "80"
    d.save(ws / "rapor.docx")
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Satis"
    ws1.append(["Ay", "Tutar"])
    for ay, tutar in [("Ocak", 100), ("Şubat", 250), ("Mart", 175)]:
        ws1.append([ay, tutar])
    wb.save(ws / "satis.xlsx")
    c = canvas.Canvas(str(ws / "fatura.pdf"))
    c.drawString(72, 750, "Invoice ML-2026-001 Total 115200 TRY")
    c.showPage()
    c.drawString(72, 750, "Page two terms")
    c.save()
    (ws / "veri.csv").write_text("urun;adet\nvida;10\nsomun;25\n", encoding="utf-8")


def test_safe_paths(tmp_path):
    root = workspace_dir(tmp_path, "../../etc", "x/../../y")
    assert tmp_path.resolve() in root.resolve().parents
    with pytest.raises(WorkspaceError):
        safe_path(root, "../../../etc/passwd")
    assert safe_path(root, "/work/a.txt") == (root / "a.txt").resolve()
    assert safe_filename("../../kötü dosya?.pdf") == "kötü dosya_.pdf"


def test_readers(ctx):
    make_docs(ctx.workspace)
    ws = ctx.workspace
    assert "120 palet" in read_document(ws / "rapor.docx") and "Mersin | 80" in read_document(ws / "rapor.docx")
    x = read_document(ws / "satis.xlsx")
    assert "Satis" in x and "Şubat\t250" in x
    pdf = read_document(ws / "fatura.pdf", page_start=1, page_end=1)
    assert "115200" in pdf and "Page two" not in pdf and "2 sayfa" in pdf
    assert "somun\t25" in read_document(ws / "veri.csv")


def test_file_tools(ctx):
    make_docs(ctx.workspace)
    listing = run(list_files(ctx))
    assert "rapor.docx" in listing and ".runs" not in listing
    assert "115200" in run(read_file("fatura.pdf", ctx))
    assert "bulunamadı" in run(read_file("yok.pdf", ctx))
    assert "Yazıldı" in run(write_file("not.md", "# Başlık", ctx))
    assert (ctx.workspace / "not.md").read_text(encoding="utf-8") == "# Başlık"
    assert "run_python" in run(write_file("x.docx", "a", ctx))
    assert any(e["type"] == "file" for e in ctx.events)
    with pytest.raises(WorkspaceError):  # doğrudan çağrıda istisna; ToolRegistry bunu "HATA" mesajına çevirir
        run(write_file("../dışarı.md", "x", ctx))


def test_run_python_local_outputs_and_files(ctx):
    make_docs(ctx.workspace)
    code = (
        "import openpyxl\n"
        "wb = openpyxl.load_workbook('satis.xlsx'); ws = wb.active\n"
        "total = sum(r[1] for r in ws.iter_rows(min_row=2, values_only=True))\n"
        "print('TOPLAM', total)\n"
        "open('sonuc.txt','w').write(str(total))\n"
    )
    out = run(run_python(code, ctx))
    assert "Çıkış kodu: 0" in out and "TOPLAM 525" in out and "sonuc.txt" in out
    assert any(e.get("path") == "sonuc.txt" for e in ctx.events)
    assert not list((ctx.workspace / ".runs").glob("*.py"))  # geçici betik silindi


def test_run_python_error_and_timeout(ctx):
    out = run(run_python("raise ValueError('bozuk')", ctx))
    assert "Çıkış kodu: 1" in out and "ValueError" in out
    out = run(run_python("import time; time.sleep(30)", ctx, timeout=5))
    assert "ZAMAN AŞIMI" in out


def test_docker_cmd_is_locked_down(tmp_path):
    cfg = Settings(sandbox_image="img:1", sandbox_memory="512m", sandbox_cpus=0.5)
    cmd = docker_cmd(cfg, tmp_path, ".runs/x.py", "n1")
    joined = " ".join(cmd)
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges", "--memory 512m", "--pids-limit"):
        assert flag in joined
    assert f"{tmp_path.resolve()}:/work:rw" in cmd and cmd[-1] == "/work/.runs/x.py"


def test_sandbox_none_and_missing_image(ctx):
    ctx.cfg.sandbox_backend = "none"
    assert "kapalı" in run(run_python("print(1)", ctx))
    ctx.cfg.sandbox_backend = "docker"
    ctx.cfg.sandbox_image = "kesinlikle-olmayan-imaj:0"
    assert "make sandbox" in run(run_python("print(1)", ctx))


def test_plan_tool(ctx):
    out = run(update_plan([{"text": "Veriyi oku", "status": "done"}, {"text": "Grafik çiz", "status": "in_progress"},
                           "Rapor yaz"], ctx))
    assert "1/3" in out and "[~] Grafik çiz" in out
    assert ctx.events[-1]["type"] == "plan" and len(ctx.events[-1]["items"]) == 3


def test_chunk_text():
    text = "\n\n".join(f"Paragraf {i} " + "kelime " * 40 for i in range(20))
    chunks = chunk_text(text, size=600, overlap=100)
    assert len(chunks) > 3 and all(len(c) <= 800 for c in chunks)
    assert "Paragraf 0" in chunks[0] and "Paragraf 19" in chunks[-1]
