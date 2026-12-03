"""Belge okuyucular: PDF, DOCX, XLSX, CSV, PPTX, metin. Hem read_file aracı hem bilgi bankası kullanır.

Ağır kütüphaneler isteğe bağlıdır; yoksa anlaşılır bir mesaj döner.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

TEXT_EXT = {".txt", ".md", ".markdown", ".json", ".xml", ".html", ".htm", ".py", ".js", ".ts", ".java", ".abap",
            ".sql", ".yaml", ".yml", ".ini", ".cfg", ".log", ".css", ".sh", ".bat", ".ps1", ".env.example", ".csv", ".tsv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}


class ReadError(Exception):
    pass


def _pdf(path: Path, page_start: int = 1, page_end: int | None = None) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise ReadError("PDF okumak için pypdf kurulu değil (make setup)") from e
    reader = PdfReader(str(path))
    n = len(reader.pages)
    s = max(1, page_start)
    e = min(n, page_end or n)
    parts = [f"[PDF: {n} sayfa; gösterilen {s}-{e}]"]
    empty = 0
    for i in range(s - 1, e):
        txt = (reader.pages[i].extract_text() or "").strip()
        if not txt:
            empty += 1
        parts.append(f"\n--- Sayfa {i + 1} ---\n{txt}")
    if empty == e - s + 1:
        parts.append("\n[Not: Sayfalarda metin katmanı yok (taranmış PDF olabilir). Görsel analiz gerekir.]")
    return "\n".join(parts)


def _docx(path: Path) -> str:
    try:
        import docx
    except ImportError as e:
        raise ReadError("DOCX okumak için python-docx kurulu değil") from e
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for ti, table in enumerate(d.tables, 1):
        parts.append(f"\n[Tablo {ti}]")
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def _xlsx(path: Path, max_rows: int = 40, sheet: str | None = None) -> str:
    try:
        import openpyxl
    except ImportError as e:
        raise ReadError("Excel okumak için openpyxl kurulu değil") from e
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    parts = [f"[Excel: sayfalar = {', '.join(wb.sheetnames)}]"]
    for ws in wb.worksheets:
        if sheet and ws.title != sheet:
            continue
        rows = []
        total = 0
        for row in ws.iter_rows(values_only=True):
            total += 1
            if len(rows) < max_rows:
                rows.append("\t".join("" if v is None else str(v) for v in row))
        parts.append(f"\n--- Sayfa: {ws.title} (≈{total} satır, ilk {min(total, max_rows)} gösteriliyor) ---")
        parts.extend(rows)
    wb.close()
    parts.append("\n[İpucu: Toplam, filtre, grafik gibi analizler için run_python ile pandas kullan.]")
    return "\n".join(parts)


def _csv(path: Path, max_rows: int = 40) -> str:
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    text = text or raw.decode("utf-8", "replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        delim = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = []
    total = 0
    for row in reader:
        total += 1
        if len(rows) < max_rows:
            rows.append("\t".join(row))
    return (f"[CSV: ≈{total} satır, ayraç {delim!r}, ilk {min(total, max_rows)} satır]\n" + "\n".join(rows) +
            "\n[İpucu: Analiz için run_python ile pandas kullan.]")


def _pptx(path: Path) -> str:
    try:
        from pptx import Presentation
    except ImportError as e:
        raise ReadError("PPTX okumak için python-pptx kurulu değil") from e
    prs = Presentation(str(path))
    parts = []
    for i, slide in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text for sh in slide.shapes if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip()]
        parts.append(f"--- Slayt {i} ---\n" + "\n".join(texts))
    return "\n".join(parts)


def read_document(path: Path, page_start: int = 1, page_end: int | None = None, sheet: str | None = None) -> str:
    """Dosyanın okunabilir metnini döndürür."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _pdf(path, page_start, page_end)
    if ext == ".docx":
        return _docx(path)
    if ext in (".xlsx", ".xlsm"):
        return _xlsx(path, sheet=sheet)
    if ext in (".csv", ".tsv"):
        return _csv(path)
    if ext == ".pptx":
        return _pptx(path)
    if ext in IMAGE_EXT:
        raise ReadError("Bu bir görsel dosya. İçeriği için analyze_image aracını kullan.")
    if ext in TEXT_EXT or ext == "":
        return path.read_text(encoding="utf-8", errors="replace")
    # bilinmeyen: metin gibi görünüyorsa oku
    head = path.read_bytes()[:2048]
    if b"\x00" in head:
        raise ReadError(f"İkili dosya ({ext}); doğrudan okunamaz. Gerekirse run_python ile işle.")
    return path.read_text(encoding="utf-8", errors="replace")


def chunk_text(text: str, size: int = 1200, overlap: int = 200) -> list[str]:
    """Paragraf sınırlarına saygı gösteren basit parçalayıcı (karakter bazlı)."""
    paras = [p.strip() for p in text.replace("\r", "").split("\n\n") if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        if len(p) > size:  # çok uzun paragrafı böl
            for i in range(0, len(p), size - overlap):
                piece = p[i:i + size]
                if cur:
                    chunks.append(cur)
                    cur = ""
                chunks.append(piece)
            continue
        if len(cur) + len(p) + 2 <= size:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            if cur:
                chunks.append(cur)
            tail = cur[-overlap:] if cur and overlap else ""
            cur = f"{tail}\n\n{p}" if tail else p
    if cur:
        chunks.append(cur)
    return chunks
