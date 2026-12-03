"""update_plan: çok adımlı işlerde ajanın planını tutması ve kullanıcıya göstermesi."""
from __future__ import annotations

from .base import Tool, ToolContext

STATUS = {"pending": "[ ]", "in_progress": "[~]", "done": "[x]"}


async def update_plan(items: list, ctx: ToolContext) -> str:
    clean = []
    for it in items or []:
        if isinstance(it, str):
            it = {"text": it, "status": "pending"}
        text = str(it.get("text") or it.get("step") or "").strip()
        status = str(it.get("status", "pending")).lower()
        if status not in STATUS:
            status = "pending"
        if text:
            clean.append({"text": text[:200], "status": status})
    if not clean:
        return "HATA: plan boş"
    ctx.state["plan"] = clean
    ctx.emit({"type": "plan", "items": clean})
    done = sum(1 for i in clean if i["status"] == "done")
    return f"Plan güncellendi ({done}/{len(clean)} tamam):\n" + "\n".join(f"{STATUS[i['status']]} {i['text']}" for i in clean)


update_plan_tool = Tool(
    name="update_plan",
    description=("3 veya daha fazla adım gerektiren işlerde önce planı yaz, her adımı bitirdikçe durumunu güncelle. "
                 "Basit sorularda kullanma."),
    parameters={
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "description": "Adımlar",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "status": {"type": "string", "enum": ["pending", "in_progress", "done"]},
                    },
                    "required": ["text", "status"],
                },
            }
        },
        "required": ["items"],
    },
    fn=update_plan, needs_ctx=True,
)
