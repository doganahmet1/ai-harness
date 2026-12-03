"""Testler için minimal MCP sunucusu (stdio, satır başına bir JSON-RPC mesajı)."""
import json
import sys

TOOLS = [
    {"name": "echo", "description": "Metni geri döndürür",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "add", "description": "İki sayıyı toplar",
     "inputSchema": {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]}},
]

for line in sys.stdin:
    msg = json.loads(line)
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params", {})
    if mid is None:
        continue  # bildirim
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        a = params.get("arguments", {})
        if params["name"] == "echo":
            result = {"content": [{"type": "text", "text": a.get("text", "")}]}
        elif params["name"] == "add":
            result = {"content": [{"type": "text", "text": str(a["a"] + a["b"])}]}
        else:
            result = {"content": [{"type": "text", "text": "bilinmeyen araç"}], "isError": True}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "yok"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}), flush=True)
