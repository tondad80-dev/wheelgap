"""Check flat and wrapped requests against a live, unrelated, read-only MCP tool."""
import json
import sys

from agent import MCP, tool

client = MCP() if len(sys.argv) == 1 else MCP(sys.argv[1:])
try:
    flat = tool({"action": "list_targets"}, client, 20)
    wrapped = tool({"action": "mcp", "name": "list_targets", "arguments": {}}, client, 20)
    assert json.loads(flat) == json.loads(wrapped)
    assert json.loads(flat)["platforms"]
    assert client.calls == [{"name": "list_targets", "isError": False}] * 2
    print("MCP_PREFLIGHT_PASS", len(json.loads(flat)["platforms"]), "platforms, 2 real tools/call replies")
finally:
    client.p.stdin.close()
    client.p.wait(timeout=15)
