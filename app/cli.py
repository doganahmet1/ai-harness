"""Terminalden hızlı deneme.

  python -m app.cli                 -> etkileşimli sohbet (çıkmak için: q)
  python -m app.cli "soru"          -> tek soru
  python -m app.cli --check         -> model sunucusu bağlantı kontrolü
"""
from __future__ import annotations

import asyncio
import sys

from .agent import Agent
from .config import settings


def _print_result(res) -> None:
    for tc in res.tool_calls:
        print(f"  [araç] {tc['name']}({tc['args']}) {tc['duration_s']}s")
    print(f"\n{res.answer}\n")
    print(f"  -- {res.steps} adım, {res.duration_s}s, token: {res.usage}, durum: {res.stopped_reason}")


async def check() -> int:
    agent = Agent()
    print(f"LLM_BASE_URL = {settings.llm_base_url}")
    try:
        models = await agent.llm.list_models()
    except Exception as e:
        print(f"HATA: model sunucusuna ulaşılamadı: {e}")
        print("İpucu: .env içinde LLM_BASE_URL'yi ayarla (Ollama: http://localhost:11434/v1)")
        return 1
    print(f"Modeller: {models}")
    loaded = await agent.llm.loaded_models()
    if loaded is not None:
        print(f"Bellekte yüklü: {loaded}")
    try:
        active = await agent.llm.model()
    except Exception as e:
        print(f"HATA: {e}")
        return 1
    print(f"Aktif model: {active}")
    if loaded is not None and active not in loaded and "--force" not in sys.argv:
        print(f"UYARI: {active} bellekte yüklü değil. İstek atmak onu yükler ve diğer modelleri bellekten atabilir.")
        print("Deneme isteği gönderilmedi. Yine de denemek için: .venv/bin/python -m app.cli --check --force")
        return 1
    t0 = asyncio.get_event_loop().time()
    msg = await agent.llm.chat([{"role": "user", "content": "Sadece 'tamam' yaz."}], max_tokens=2000)
    elapsed = asyncio.get_event_loop().time() - t0
    from .llm import strip_thinking
    print(f"Deneme cevabı: {strip_thinking(msg.get('content'))[:200]!r}  ({elapsed:.1f}s, LLM_THINK={settings.llm_think})")
    if msg.get("reasoning") or msg.get("reasoning_content"):
        print("  (model ayrıca düşünme çıktısı üretti)")
    return 0


async def main(argv: list[str]) -> int:
    if argv and argv[0] == "--check":
        return await check()
    agent = Agent()
    if argv:
        _print_result(await agent.run([{"role": "user", "content": " ".join(argv)}]))
        return 0
    history: list[dict] = []
    print(f"{settings.assistant_name} — çıkmak için q")
    while True:
        try:
            q = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if q in ("q", "quit", "exit"):
            return 0
        if not q:
            continue
        history.append({"role": "user", "content": q})
        res = await agent.run(history)
        history.append({"role": "assistant", "content": res.answer})
        _print_result(res)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
