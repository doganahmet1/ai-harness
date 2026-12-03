"""Oturum başına çalışma alanı: kullanıcının yüklediği ve ajanın ürettiği dosyalar.

Yapı: DATA_DIR/workspaces/<user>/<session>/  (dosyalar doğrudan burada; .runs/ geçici kod dosyaları)
Tüm yollar bu kökün dışına çıkamaz (path traversal engeli).
"""
from __future__ import annotations

import re
import time
from pathlib import Path

SAFE_SEG = re.compile(r"[^A-Za-z0-9._-]")
HIDDEN = {".runs"}


class WorkspaceError(Exception):
    pass


def _seg(s: str) -> str:
    s = SAFE_SEG.sub("_", s or "default")[:64]
    return s if s.strip("._") else "default"


def workspace_dir(data_dir: Path, user_id: str, session_id: str) -> Path:
    d = Path(data_dir) / "workspaces" / _seg(user_id) / _seg(session_id or "nosession")
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_path(root: Path, rel: str) -> Path:
    rel = (rel or "").replace("\\", "/")
    if rel.startswith("/work/"):
        rel = rel[len("/work/"):]
    rel = rel.lstrip("/")
    p = (root / rel).resolve()
    if p != root.resolve() and root.resolve() not in p.parents:
        raise WorkspaceError("Çalışma alanı dışına erişim engellendi")
    return p


def safe_filename(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    stem = re.sub(r"[^\w.\- ()]", "_", name, flags=re.UNICODE).strip() or "dosya"
    return stem[:150]


def list_files(root: Path) -> list[dict]:
    out = []
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and not (set(rel.parts) & HIDDEN):
            st = p.stat()
            out.append({"path": str(rel).replace("\\", "/"), "size": st.st_size, "modified": st.st_mtime})
    return out


def snapshot(root: Path) -> dict[str, float]:
    return {f["path"]: f["modified"] for f in list_files(root)}


def changed_since(root: Path, before: dict[str, float]) -> list[str]:
    now = snapshot(root)
    return sorted(p for p, m in now.items() if p not in before or before[p] < m)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def cleanup_runs(root: Path, older_than_s: int = 3600) -> None:
    runs = root / ".runs"
    if runs.exists():
        for p in runs.iterdir():
            if time.time() - p.stat().st_mtime > older_than_s:
                p.unlink(missing_ok=True)
