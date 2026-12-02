"""Son eval sonucundaki başarısız görevleri cevaplarıyla gösterir.

  .venv/bin/python -m scripts.last          -> sadece başarısızlar
  .venv/bin/python -m scripts.last all      -> hepsi
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

results = sorted((Path(__file__).resolve().parent.parent / "evals" / "results").glob("*.json"))
if not results:
    sys.exit("Henüz eval sonucu yok (make evalq / make eval).")
data = json.loads(results[-1].read_text(encoding="utf-8"))
show_all = len(sys.argv) > 1 and sys.argv[1] == "all"
print(f"{results[-1].name}  model={data['model']}  toplam={data['total']}  think={data.get('think')}\n")
for r in data["rows"]:
    if r["pass"] and not show_all:
        continue
    print(f"{'OK  ' if r['pass'] else 'FAIL'} {r['id']}  araçlar={r['tools']}  {r['duration_s']}s")
    for f in r["fails"]:
        print(f"     neden: {f}")
    print("     cevap: " + r["answer"][:700].replace("\n", "\n            "))
    print()
