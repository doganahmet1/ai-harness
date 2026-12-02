from .base import Tool, ToolRegistry
from .basic import calculator_tool, time_tool
from .web import web_fetch_tool, web_search_tool


def default_registry(web: bool = True) -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(calculator_tool)
    reg.register(time_tool)
    if web:
        reg.register(web_search_tool)
        reg.register(web_fetch_tool)
    return reg


__all__ = ["Tool", "ToolRegistry", "default_registry"]
