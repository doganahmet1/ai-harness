"""Skills: skills/<ad>/SKILL.md dosyalarındaki uzmanlık talimatları.

System prompt'a sadece ad + açıklama listesi girer (kısa); ajan gerektiğinde load_skill ile tam talimatı yükler.
Yeni skill eklemek = yeni klasör + SKILL.md. Kod değişikliği gerekmez.

SKILL.md biçimi:
    ---
    name: veri-analizi
    description: Excel/CSV verisini analiz edip özet ve grafik üretme
    ---
    (talimatlar...)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .base import Tool, ToolContext

FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.DOTALL)


@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: Path
    triggers: list[str] = field(default_factory=list)  # mesajda geçerse skill otomatik eklenir


def load_skills(skills_dir: Path) -> dict[str, Skill]:
    skills: dict[str, Skill] = {}
    if not skills_dir or not Path(skills_dir).exists():
        return skills
    for f in sorted(Path(skills_dir).glob("*/SKILL.md")):
        text = f.read_text(encoding="utf-8")
        m = FRONT.match(text)
        meta, body = ({}, text)
        if m:
            body = m.group(2)
            for line in m.group(1).splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
        name = meta.get("name") or f.parent.name
        triggers = [x.strip().lower() for x in meta.get("triggers", "").split(",") if x.strip()]
        skills[name] = Skill(name=name, description=meta.get("description", ""), body=body.strip(), path=f.parent,
                             triggers=triggers)
    return skills


def skills_section(skills: dict[str, Skill]) -> str:
    if not skills:
        return ""
    lines = "\n".join(f"- {s.name}: {s.description}" for s in skills.values())
    return ("## Skills (uzmanlık talimatları)\n"
            "Görev aşağıdakilerden biriyle ilgiliyse, işe başlamadan önce load_skill ile talimatı yükle ve uygula:\n" + lines)


async def load_skill(name: str, ctx: ToolContext) -> str:
    skills: dict[str, Skill] = ctx.state.get("skills", {})
    s = skills.get(name) or next((v for k, v in skills.items() if k.lower() == name.lower()), None)
    if s is None:
        return f"HATA: '{name}' adında skill yok. Mevcut: {', '.join(skills) or '(yok)'}"
    extras = [p.name for p in s.path.iterdir() if p.is_file() and p.name != "SKILL.md"]
    tail = f"\n\n(Ek dosyalar: {', '.join(extras)})" if extras else ""
    return f"# Skill: {s.name}\n\n{s.body}{tail}"


load_skill_tool = Tool(
    name="load_skill",
    description="Bir skill'in (uzmanlık talimatı) tam içeriğini yükler. System prompt'taki skill listesinden ad ver.",
    parameters={"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    fn=load_skill, needs_ctx=True,
)
