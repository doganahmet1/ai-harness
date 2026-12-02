"""Hız ölçümü: düşünme açık/kapalı, prompt işleme ve üretim hızı (Ollama metrikleri).

  .venv/bin/python -m scripts.bench
"""
from __future__ import annotations

import asyncio
import time

from app.config import settings
from app.llm import LLMClient, strip_thinking

PROMPTS = [
    ("kısa", "Türkiye'nin başkenti neresi? Tek kelimeyle cevap ver."),
    ("uzun", "Yapay zekâ ajanlarının iş hayatındaki kullanımını anlatan yaklaşık 120 kelimelik bir paragraf yaz."),
]


async def one(think: str, label: str, prompt: str) -> None:
    settings.llm_think = think
    llm = LLMClient(settings)
    t0 = time.time()
    msg = await llm.chat([{"role": "user", "content": prompt}], max_tokens=1500)
    wall = time.time() - t0
    u = msg.get("_usage", {})
    gen_tps = u.get("completion_tokens", 0) / u["gen_s"] if u.get("gen_s") else 0
    pp_tps = u.get("prompt_tokens", 0) / u["prompt_s"] if u.get("prompt_s") else 0
    think_len = len(msg.get("reasoning") or "")
    print(f"think={think:<7} {label:<5} toplam={wall:6.1f}s  yükleme={u.get('load_s', 0):5.1f}s  "
          f"prompt={u.get('prompt_tokens', 0):>4} tok @ {pp_tps:6.0f} tok/s  "
          f"üretim={u.get('completion_tokens', 0):>4} tok @ {gen_tps:5.1f} tok/s  düşünme={think_len} kr  "
          f"cevap={strip_thinking(msg.get('content'))[:40]!r}")


async def main() -> None:
    llm = LLMClient(settings)
    print(f"Model: {await llm.model()}  backend: {'ollama' if llm.is_ollama() else 'openai'}  bellekte: {await llm.loaded_models()}\n")
    for think in ("on", "off"):
        for label, prompt in PROMPTS:
            await one(think, label, prompt)


if __name__ == "__main__":
    asyncio.run(main())
