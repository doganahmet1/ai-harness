"""Minimal MCP (Model Context Protocol) istemcisi — stdio taşıması, JSON-RPC 2.0.

config/mcp.json:
    {"servers": {
        "dosyalar": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "/data/ortak"],
                     "env": {}, "enabled": true, "timeout": 60}
    }}

Her sunucunun araçları ajana `<sunucu>__<araç>` adıyla eklenir.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from .tools.base import Tool, ToolRegistry

log = logging.getLogger("mcp")
PROTOCOL_VERSION = "2024-11-05"


class MCPError(Exception):
    pass


class MCPServer:
    def __init__(self, name: str, command: str, args: list[str] | None = None, env: dict[str, str] | None = None,
                 timeout: float = 60):
        self.name = name
        self.command = command
        self.args = args or []
        self.env = env or {}
        self.timeout = timeout
        self.proc: asyncio.subprocess.Process | None = None
        self._id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._reader: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self.tools: list[dict[str, Any]] = []
        self.server_info: dict[str, Any] = {}

    async def start(self) -> None:
        env = {**os.environ, **self.env}
        self.proc = await asyncio.create_subprocess_exec(
            self.command, *self.args, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            limit=16 * 1024 * 1024)
        self._reader = asyncio.create_task(self._read_loop())
        init = await self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "ai-harness", "version": "0.2"}})
        self.server_info = init.get("serverInfo", {})
        await self.notify("notifications/initialized", {})
        res = await self.request("tools/list", {})
        self.tools = res.get("tools", [])

    async def _read_loop(self) -> None:
        assert self.proc and self.proc.stdout
        try:
            while True:
                line = await self.proc.stdout.readline()
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                mid = msg.get("id")
                if mid is not None and mid in self._pending and ("result" in msg or "error" in msg):
                    fut = self._pending.pop(mid)
                    if not fut.done():
                        fut.set_result(msg)
        finally:
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(MCPError(f"MCP sunucusu '{self.name}' kapandı"))
            self._pending.clear()

    async def _send(self, payload: dict[str, Any]) -> None:
        if not self.proc or not self.proc.stdin or self.proc.returncode is not None:
            raise MCPError(f"MCP sunucusu '{self.name}' çalışmıyor")
        self.proc.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode())
        await self.proc.stdin.drain()

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            self._id += 1
            mid = self._id
            fut = asyncio.get_running_loop().create_future()
            self._pending[mid] = fut
            await self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        try:
            msg = await asyncio.wait_for(fut, timeout=self.timeout)
        except asyncio.TimeoutError as e:
            self._pending.pop(mid, None)
            raise MCPError(f"{self.name}.{method} zaman aşımı ({self.timeout}s)") from e
        if "error" in msg:
            raise MCPError(f"{self.name}.{method}: {msg['error'].get('message', msg['error'])}")
        return msg.get("result", {})

    async def notify(self, method: str, params: dict[str, Any]) -> None:
        await self._send({"jsonrpc": "2.0", "method": method, "params": params})

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        res = await self.request("tools/call", {"name": name, "arguments": arguments})
        parts = []
        for c in res.get("content", []):
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif c.get("type") == "resource":
                parts.append(json.dumps(c.get("resource", {}), ensure_ascii=False)[:4000])
            else:
                parts.append(f"[{c.get('type')} içerik]")
        text = "\n".join(parts) or "(boş sonuç)"
        return ("HATA: " + text) if res.get("isError") else text

    async def close(self) -> None:
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.terminate()
                await asyncio.wait_for(self.proc.wait(), timeout=5)
            except (ProcessLookupError, asyncio.TimeoutError):
                try:
                    self.proc.kill()
                except ProcessLookupError:
                    pass
        if self._reader:
            self._reader.cancel()


def _tool_name(server: str, tool: str) -> str:
    raw = f"{server}__{tool}"
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in raw)[:64]


class MCPManager:
    def __init__(self) -> None:
        self.servers: dict[str, MCPServer] = {}
        self.errors: dict[str, str] = {}

    async def start_from_config(self, path: Path) -> None:
        if not path or not Path(path).exists():
            return
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        for name, spec in (cfg.get("servers") or {}).items():
            if not spec.get("enabled", True):
                continue
            srv = MCPServer(name, spec["command"], spec.get("args"), spec.get("env"), float(spec.get("timeout", 60)))
            try:
                await asyncio.wait_for(srv.start(), timeout=float(spec.get("start_timeout", 60)))
                self.servers[name] = srv
                log.info("MCP %s: %d araç", name, len(srv.tools))
            except Exception as e:  # bir sunucu bozuksa diğerleri çalışmaya devam eder
                self.errors[name] = f"{type(e).__name__}: {e}"
                await srv.close()

    def register_tools(self, registry: ToolRegistry) -> list[str]:
        names = []
        for sname, srv in self.servers.items():
            for t in srv.tools:
                tname = _tool_name(sname, t["name"])

                async def fn(_srv=srv, _tool=t["name"], **kwargs) -> str:
                    return await _srv.call_tool(_tool, kwargs)

                schema = t.get("inputSchema") or {"type": "object", "properties": {}}
                registry.register(Tool(name=tname, description=f"[MCP:{sname}] {t.get('description', '')}"[:1000],
                                       parameters=schema, fn=fn))
                names.append(tname)
        return names

    def status(self) -> dict[str, Any]:
        return {"servers": {n: {"tools": [t["name"] for t in s.tools], "info": s.server_info} for n, s in self.servers.items()},
                "errors": self.errors}

    async def close(self) -> None:
        for s in self.servers.values():
            await s.close()
        self.servers.clear()
