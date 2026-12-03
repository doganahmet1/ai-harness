"""run_python: kodu izole bir sandbox'ta çalıştırır (hesaplama, veri analizi, grafik, Word/Excel/PDF/PPTX üretimi).

Arka uçlar (SANDBOX_BACKEND):
  docker  (varsayılan) — her çağrıda tek kullanımlık container: ağ yok, salt okunur kök, kaynak limitleri,
                         yetkiler düşürülmüş; sadece oturumun çalışma alanı /work olarak bağlanır.
  local   — SADECE GELİŞTİRME/TEST: host'ta alt süreç (ağ izolasyonu YOK). Paylaşımlı sunucuda kullanma.
  none    — araç kapalı.
"""
from __future__ import annotations

import asyncio
import os
import sys
import uuid
from pathlib import Path

from ..workspace import changed_since, cleanup_runs, human_size, snapshot
from .base import Tool, ToolContext

MAX_OUT = 8000
_image_ok: dict[str, bool] = {}


def _trim(s: str, n: int = MAX_OUT) -> str:
    return s if len(s) <= n else s[: n // 2] + f"\n...[{len(s) - n} karakter kısaltıldı]...\n" + s[-n // 2:]


async def _exec(cmd: list[str], timeout: int, cwd: Path | None = None, env: dict | None = None,
                on_timeout: list[str] | None = None) -> tuple[int, str, str, bool]:
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(cwd) if cwd else None, env=env,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), False
    except asyncio.TimeoutError:
        if on_timeout:
            k = await asyncio.create_subprocess_exec(*on_timeout, stdout=asyncio.subprocess.DEVNULL,
                                                     stderr=asyncio.subprocess.DEVNULL)
            await k.wait()
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        await proc.wait()
        return -9, "", "", True


async def docker_image_available(image: str) -> bool:
    if image in _image_ok:
        return _image_ok[image]
    try:
        code, _, _, _ = await _exec(["docker", "image", "inspect", image], timeout=15)
    except FileNotFoundError:
        code = 1
    _image_ok[image] = code == 0
    return _image_ok[image]


def docker_cmd(cfg, ws: Path, script_rel: str, name: str) -> list[str]:
    uid, gid = (os.getuid(), os.getgid()) if hasattr(os, "getuid") else (1000, 1000)
    return [
        "docker", "run", "--rm", "--name", name,
        "--network", "none",
        "--memory", cfg.sandbox_memory, "--memory-swap", cfg.sandbox_memory,
        "--cpus", str(cfg.sandbox_cpus), "--pids-limit", "256",
        "--read-only", "--tmpfs", "/tmp:rw,size=512m",
        "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
        "-u", f"{uid}:{gid}", "-e", "HOME=/tmp", "-e", "MPLBACKEND=Agg", "-e", "PYTHONUNBUFFERED=1",
        "-v", f"{ws.resolve()}:/work:rw", "-w", "/work",
        cfg.sandbox_image, "python", f"/work/{script_rel}",
    ]


PRELUDE = (
    "import os, sys\n"
    "os.chdir(os.path.dirname(os.path.abspath(__file__)) + '/..')\n"
    "try:\n"
    "    import matplotlib; matplotlib.use('Agg')\n"
    "except Exception:\n"
    "    pass\n"
)


async def run_python(code: str, ctx: ToolContext, timeout: int = 0) -> str:
    cfg = ctx.cfg
    if cfg is None or ctx.workspace is None:
        return "HATA: sandbox yapılandırması yok"
    backend = cfg.sandbox_backend
    if backend == "none":
        return "HATA: kod çalıştırma kapalı (SANDBOX_BACKEND=none)"
    ws = ctx.workspace
    runs = ws / ".runs"
    runs.mkdir(exist_ok=True)
    cleanup_runs(ws)
    rid = uuid.uuid4().hex[:10]
    script = runs / f"run_{rid}.py"
    script.write_text(PRELUDE + code, encoding="utf-8")
    limit = max(5, min(int(timeout or cfg.sandbox_timeout), 600))
    before = snapshot(ws)

    if backend == "docker":
        if not await docker_image_available(cfg.sandbox_image):
            return (f"HATA: sandbox imajı '{cfg.sandbox_image}' bulunamadı. Sunucuda bir kez `make sandbox` çalıştırılmalı.")
        name = f"ah-sbx-{rid}"
        code_, out, err, timed_out = await _exec(docker_cmd(cfg, ws, f".runs/{script.name}", name), timeout=limit + 15,
                                                 on_timeout=["docker", "kill", name])
    elif backend == "local":
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(ws), "MPLBACKEND": "Agg", "PYTHONUNBUFFERED": "1"}
        code_, out, err, timed_out = await _exec([sys.executable, "-I", str(script)], timeout=limit, cwd=ws, env=env)
    else:
        return f"HATA: bilinmeyen SANDBOX_BACKEND={backend}"

    script.unlink(missing_ok=True)
    new_files = changed_since(ws, before)
    for f in new_files:
        p = ws / f
        ctx.emit({"type": "file", "path": f, "size": p.stat().st_size if p.exists() else 0})

    parts = []
    if timed_out:
        parts.append(f"ZAMAN AŞIMI: kod {limit} saniyede bitmedi ve durduruldu.")
    else:
        parts.append(f"Çıkış kodu: {code_}")
    if out.strip():
        parts.append("STDOUT:\n" + _trim(out))
    if err.strip():
        parts.append("STDERR:\n" + _trim(err, 4000))
    if new_files:
        parts.append("Oluşan/değişen dosyalar (kullanıcı indirebilir):\n" +
                     "\n".join(f"- {f} ({human_size((ws / f).stat().st_size)})" for f in new_files if (ws / f).exists()))
    if not out.strip() and not err.strip() and not new_files and not timed_out:
        parts.append("(Çıktı yok. Sonucu görmek için print() kullan.)")
    return "\n".join(parts)


run_python_tool = Tool(
    name="run_python",
    description=(
        "Python kodunu izole bir sandbox'ta çalıştırır (internet YOK). Çalışma dizini kullanıcının dosyalarının "
        "olduğu klasördür. Hesaplama, veri analizi (pandas, numpy), grafik (matplotlib → savefig ile png kaydet), "
        "Word (python-docx), Excel (openpyxl/xlsxwriter), PowerPoint (python-pptx), PDF (reportlab) üretmek için kullan. "
        "Sonuçları print() ile yazdır; üretilen dosyalar kullanıcıya indirme bağlantısı olarak gösterilir."
    ),
    parameters={
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Çalıştırılacak tam Python kodu"},
            "timeout": {"type": "integer", "description": "Saniye (varsayılan 60, en fazla 600)"},
        },
        "required": ["code"],
    },
    fn=run_python, needs_ctx=True,
)
