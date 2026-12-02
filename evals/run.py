"""Eval çalıştırıcı: gerçek model sunucusuna karşı görevleri koşar ve puanlar.

  python -m evals.run                 -> tüm görevler (core + hard)
  python -m evals.run --set hard      -> sadece evals/tasks/hard.jsonl
  python -m evals.run --only web      -> id veya kategori içinde 'web' geçenler
  python -m evals.run --no-web        -> internet gerektiren görevleri atla

Görev alanları: id, category, prompt VEYA messages (çok turlu), checks, fixtures (isteğe bağlı).
fixtures.document verilirse ajana o metni döndüren bir read_document aracı eklenir.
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

from app.agent import Agent
from app.config import settings
from app.tools import Tool, default_registry
from evals.checks import score

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"


def load_tasks(task_set: str = "") -> list[dict]:
    tasks = []
    for f in sorted((ROOT / "tasks").glob("*.jsonl")):
        if task_set and f.stem != task_set:
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    task = json.loads(line)
                except json.JSONDecodeError as e:
                    raise SystemExit(f"{f.name}:{n} geçersiz JSON: {e}")
                task["set"] = f.stem
                tasks.append(task)
    return tasks


def fixture_tool(document: str) -> Tool:
    async def read_document() -> str:
        return document

    return Tool(
        name="read_document",
        description="Kullanıcının paylaştığı belgeyi (fatura, e-posta, rapor vb.) okur ve metnini döndürür.",
        parameters={"type": "object", "properties": {}, "required": []},
        fn=read_document,
    )


def task_messages(task: dict) -> list[dict]:
    if "messages" in task:
        return [dict(m) for m in task["messages"]]
    return [{"role": "user", "content": task["prompt"]}]


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "nogit"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--set", default="", help="core | hard (boş = hepsi)")
    args = ap.parse_args()

    tasks = [t for t in load_tasks(args.set) if args.only in t["id"] or args.only in t["category"]]
    if args.no_web:
        tasks = [t for t in tasks if t["category"] != "web_research"]
    base_agent = Agent(tools=default_registry(web=not args.no_web))
    model = await base_agent.llm.model()
    print(f"Model: {model} | {len(tasks)} görev\n")

    rows, by_cat = [], defaultdict(lambda: [0, 0])
    t_all = time.time()
    for t in tasks:
        agent = base_agent
        if t.get("fixtures", {}).get("document"):
            reg = default_registry(web=not args.no_web)
            reg.register(fixture_tool(t["fixtures"]["document"]))
            agent = Agent(llm=base_agent.llm, tools=reg, cfg=base_agent.cfg)
        try:
            res = await agent.run(task_messages(t))
            used = [tc["name"] for tc in res.tool_calls]
            ok, fails = score(t, res.answer, used)
            row = {"id": t["id"], "category": t["category"], "pass": ok, "fails": fails, "tools": used,
                   "duration_s": res.duration_s, "steps": res.steps, "usage": res.usage, "answer": res.answer[:1500]}
        except Exception as e:
            ok, row = False, {"id": t["id"], "category": t["category"], "pass": False,
                              "fails": [f"istisna: {type(e).__name__}: {e}"], "tools": [], "duration_s": 0, "steps": 0, "answer": ""}
        row["set"] = t["set"]
        rows.append(row)
        by_cat[t["category"]][0] += int(ok)
        by_cat[t["category"]][1] += 1
        mark = "OK  " if ok else "FAIL"
        print(f"{mark} {t['id']:<26} {row['duration_s']:>6}s  {'; '.join(row['fails'])[:110]}", flush=True)

    passed = sum(r["pass"] for r in rows)
    print("\nKategori skorları:")
    for cat, (p, n) in sorted(by_cat.items()):
        print(f"  {cat:<16} {p}/{n}")
    total = f"{passed}/{len(rows)}"
    by_set: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        by_set[r["set"]][0] += int(r["pass"])
        by_set[r["set"]][1] += 1
    print("Set skorları: " + ", ".join(f"{s} {p}/{n}" for s, (p, n) in sorted(by_set.items())))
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
                               "by_set": {k: f"{p}/{n}" for k, (p, n) in by_set.items()},
                               "by_category": {k: f"{p}/{n}" for k, (p, n) in by_cat.items()}, "rows": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Sonuç dosyası: {out.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
