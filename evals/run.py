"""Eval çalıştırıcı: gerçek model sunucusuna karşı görevleri koşar ve puanlar.

  python -m evals.run                 -> tüm görevler
  python -m evals.run --only web      -> id veya kategori içinde 'web' geçenler
  python -m evals.run --no-web        -> internet gerektiren görevleri atla
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.agent import Agent
from app.config import settings
from app.tools import default_registry

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"


def load_tasks() -> list[dict]:
    tasks = []
    for f in sorted((ROOT / "tasks").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                tasks.append(json.loads(line))
    return tasks


TR_DAYS = ["pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar"]


def score(task: dict, answer: str, tools_used: list[str]) -> tuple[bool, list[str]]:
    c = task.get("checks", {})
    fails = []
    low = answer.lower()
    if c.get("contains_today_weekday"):
        today = datetime.now(ZoneInfo("Europe/Istanbul"))
        names = [TR_DAYS[today.weekday()], today.strftime("%A").lower()]
        if not any(n in low for n in names):
            fails.append(f"bugünün günü yok: {names}")
    if "contains_any" in c and not any(s.lower() in low for s in c["contains_any"]):
        fails.append(f"şunlardan biri yok: {c['contains_any']}")
    if "not_contains_any" in c and any(s.lower() in low for s in c["not_contains_any"]):
        fails.append(f"yasaklı ifade var: {c['not_contains_any']}")
    if "regex" in c and not re.search(c["regex"], answer):
        fails.append(f"regex eşleşmedi: {c['regex']}")
    if "not_regex" in c and re.search(c["not_regex"], answer):
        fails.append(f"yasaklı regex eşleşti: {c['not_regex']}")
    if "tool_used" in c and c["tool_used"] not in tools_used:
        fails.append(f"{c['tool_used']} kullanılmadı (kullanılan: {tools_used})")
    if c.get("no_tool") and tools_used:
        fails.append(f"gereksiz araç: {tools_used}")
    if "max_chars" in c and len(answer) > c["max_chars"]:
        fails.append(f"çok uzun: {len(answer)} > {c['max_chars']}")
    if not answer.strip():
        fails.append("boş cevap")
    return (not fails), fails


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "nogit"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--no-web", action="store_true")
    args = ap.parse_args()

    tasks = [t for t in load_tasks() if args.only in t["id"] or args.only in t["category"]]
    if args.no_web:
        tasks = [t for t in tasks if t["category"] != "web_research"]
    agent = Agent(tools=default_registry(web=not args.no_web))
    model = await agent.llm.model()
    print(f"Model: {model} | {len(tasks)} görev\n")

    rows, by_cat = [], defaultdict(lambda: [0, 0])
    t_all = time.time()
    for t in tasks:
        try:
            res = await agent.run([{"role": "user", "content": t["prompt"]}])
            used = [tc["name"] for tc in res.tool_calls]
            ok, fails = score(t, res.answer, used)
            row = {"id": t["id"], "category": t["category"], "pass": ok, "fails": fails, "tools": used,
                   "duration_s": res.duration_s, "steps": res.steps, "usage": res.usage, "answer": res.answer[:1500]}
        except Exception as e:
            ok, row = False, {"id": t["id"], "category": t["category"], "pass": False,
                              "fails": [f"istisna: {type(e).__name__}: {e}"], "tools": [], "duration_s": 0, "steps": 0, "answer": ""}
        rows.append(row)
        by_cat[t["category"]][0] += int(ok)
        by_cat[t["category"]][1] += 1
        mark = "OK  " if ok else "FAIL"
        print(f"{mark} {t['id']:<22} {row['duration_s']:>6}s  {'; '.join(row['fails'])[:90]}")

    passed = sum(r["pass"] for r in rows)
    print("\nKategori skorları:")
    for cat, (p, n) in sorted(by_cat.items()):
        print(f"  {cat:<14} {p}/{n}")
    total = f"{passed}/{len(rows)}"
    agg: dict[str, float] = {}
    for r in rows:
        for k, v in (r.get("usage") or {}).items():
            agg[k] = agg.get(k, 0) + v
    if agg.get("gen_s"):
        print(f"Model süresi: yükleme {agg.get('load_s', 0):.0f}s, prompt işleme {agg.get('prompt_s', 0):.0f}s, "
              f"üretim {agg['gen_s']:.0f}s; {agg.get('completion_tokens', 0):.0f} token @ "
              f"{agg.get('completion_tokens', 0) / agg['gen_s']:.1f} tok/s")
    durs = sorted(r["duration_s"] for r in rows if r["duration_s"])
    median = durs[len(durs) // 2] if durs else 0
    print(f"\nTOPLAM: {total}  ({round(100 * passed / max(1, len(rows)))}%)  süre: {round(time.time() - t_all)}s  medyan: {median}s  LLM_THINK={settings.llm_think}")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{datetime.now():%Y%m%d-%H%M}-{git_commit()}.json"
    out.write_text(json.dumps({"model": model, "commit": git_commit(), "total": total, "think": settings.llm_think,
                               "by_category": {k: f"{p}/{n}" for k, (p, n) in by_cat.items()}, "rows": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Sonuç dosyası: {out.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
