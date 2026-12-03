"""Terminalden kullanım (tüm araçlarla, oturum kaydıyla).

  python -m app.cli                 -> etkileşimli sohbet (çıkmak için: q, yeni oturum: /yeni, dosya: /dosya yol)
  python -m app.cli "soru"          -> tek soru
  python -m app.cli --check [--force] -> model sunucusu bağlantı kontrolü
"""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

from .config import settings
from .llm import LLMClient, strip_thinking


async def check() -> int:
    llm = LLMClient(settings)
    print(f"LLM_BASE_URL = {settings.llm_base_url}  (num_ctx={settings.llm_num_ctx}, think={settings.llm_think})")
    try:
        models = await llm.list_models()
    except Exception as e:
        print(f"HATA: model sunucusuna ulaşılamadı: {e}")
        print("İpucu: .env içinde LLM_BASE_URL'yi ayarla (Ollama: http://localhost:11434/v1)")
        return 1
    print(f"Modeller: {models}")
    loaded = await llm.loaded_models()
    if loaded is not None:
        print(f"Bellekte yüklü: {loaded}")
    try:
        active = await llm.model()
    except Exception as e:
        print(f"HATA: {e}")
        return 1
    print(f"Aktif model: {active}")
    if loaded is not None and active not in loaded and "--force" not in sys.argv:
        print(f"UYARI: {active} bellekte yüklü değil. İstek atmak onu yükler ve diğer modelleri bellekten atabilir.")
        print("Deneme isteği gönderilmedi. Yine de denemek için: .venv/bin/python -m app.cli --check --force")
        return 1
    t0 = asyncio.get_event_loop().time()
    msg = await llm.chat([{"role": "user", "content": "Sadece 'tamam' yaz."}], max_tokens=2000)
    print(f"Deneme cevabı: {strip_thinking(msg.get('content'))[:200]!r}  ({asyncio.get_event_loop().time() - t0:.1f}s)")
    return 0


async def ask(h, sid: str, text: str) -> None:
    async for ev in h.chat_stream("cli", sid, text):
        t = ev["type"]
        if t == "token":
            print(ev["text"], end="", flush=True)
        elif t == "tool_call":
            arg = next((str(v) for v in ev["args"].values()), "")[:70]
            print(f"\n  [araç] {ev['name']}: {arg}", flush=True)
        elif t == "tool_result":
            print(f"  [{'hata' if ev['error'] else 'tamam'} {ev['duration_s']}s]", flush=True)
        elif t == "plan":
            print("  [plan] " + " | ".join(f"{'x' if i['status'] == 'done' else ' '} {i['text']}" for i in ev["items"]))
        elif t == "file":
            print(f"  [dosya] {h.workspace('cli', sid) / ev['path']}")
        elif t == "compacted":
            print(f"  [eski {ev['removed']} mesaj özetlendi]")
        elif t == "final":
            u = ev.get("usage", {})
            print(f"\n  -- {ev['steps']} adım, {ev['duration_s']}s, {int(u.get('completion_tokens', 0))} token\n")
        elif t == "error":
            print(f"\nHATA: {ev['message']}\n")


async def main(argv: list[str]) -> int:
    if argv and argv[0] == "--check":
        return await check()
    from .service import Harness
    h = Harness(settings)
    await h.startup()
    try:
        sid = h.store.create_session("cli", "terminal")["id"]
        if argv:
            await ask(h, sid, " ".join(argv))
            return 0
        print(f"{settings.assistant_name} — çıkmak: q | yeni oturum: /yeni | dosya ekle: /dosya <yol>")
        print(f"Çalışma alanı: {h.workspace('cli', sid)}")
        while True:
            try:
                q = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                return 0
            if q in ("q", "quit", "exit"):
                return 0
            if q == "/yeni":
                sid = h.store.create_session("cli", "terminal")["id"]
                print(f"Yeni oturum. Çalışma alanı: {h.workspace('cli', sid)}")
                continue
            if q.startswith("/dosya "):
                src = Path(q[7:].strip()).expanduser()
                if src.is_file():
                    shutil.copy2(src, h.workspace("cli", sid) / src.name)
                    print(f"Eklendi: {src.name}")
                else:
                    print("Dosya bulunamadı")
                continue
            if q:
                await ask(h, sid, q)
    finally:
        await h.shutdown()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
