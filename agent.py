"""A short-context tool loop for the public packaging case. No case-specific repair logic."""
import json
import shlex
import subprocess
import time
import urllib.request

SERVER = "http://127.0.0.1:19357/v1/chat/completions"
SYSTEM = """You are a Python packaging engineer working in /project. Inspect the files, make the smallest working repair, and verify it before finishing. Reply with exactly ONE JSON object per turn. Actions:
{"action":"list","path":"."}
{"action":"read","path":"file","line":1}
{"action":"search","path":"file","pattern":"regex"}
{"action":"replace","path":"file","old":"unique literal text","new":"replacement"}
{"action":"run","argv":["uv","sync","--locked"]} (use uv lock, uv sync, uv pip, uv export, pip, python -m pip, python -m unittest, or .venv/bin/python -m pytest)
{"action":"done","summary":"what changed and which checks actually passed or failed"}
The commands run on the target and share the working directory. Each starts a new process. PyPI is reachable. Time is limited. Do not output a plan or shell syntax; act using one JSON object. Use lock tooling for generated files."""
FILE_ACTIONS = {"list", "read", "search", "replace"}

def clipped(s, size=3000):
    if len(s) <= size:
        return s
    return s[:size//3] + "\n... [truncated] ...\n" + s[-(2*size//3):]

def allowed(argv):
    if not isinstance(argv,list) or not all(isinstance(s,str) for s in argv):
        return False
    if len(argv) < 2:
        return False
    if argv[0] == "uv":
        return argv[1] in {"sync","lock","pip","export","tree","--version","--help"}
    if argv[0] in {"pip", "pip3", ".venv/bin/pip"}:
        return argv[1] in {"install","index","list","show","--version","--help"}
    if argv[0] in {"python","python3",".venv/bin/python"}:
        return len(argv)>=3 and argv[1]=="-m" and argv[2] in {"unittest","pytest","pip"}
    return argv[0] in {"pytest",".venv/bin/pytest"}

class MCP:
    def __init__(self, command=None):
        self.calls = []
        if command is None:
            command = ["docker","exec","-i","project","env","PYTHONPATH=/runtime","python","-m","wheelgap.mcp"]
        self.p = subprocess.Popen(command,
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.n = 0
        self.call("initialize", {"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"packaging-bench","version":"1"}})
        self.send({"jsonrpc":"2.0","method":"notifications/initialized"})
        self.tools = {t["name"]:t for t in self.call("tools/list",{})["tools"]}

    def send(self,data):
        self.p.stdin.write(json.dumps(data)+"\n")
        self.p.stdin.flush()

    def call(self,method,params):
        self.n += 1
        self.send({"jsonrpc":"2.0","id":self.n,"method":method,"params":params})
        while line := self.p.stdout.readline():
            reply=json.loads(line)
            if reply.get("id")==self.n:
                if "error" in reply:
                    raise ValueError(reply["error"])
                return reply["result"]
        raise RuntimeError("MCP server exited")

    def index(self):
        items=[]
        for name,t in self.tools.items():
            schema=t["inputSchema"]
            items.append(name+"("+", ".join(schema.get("properties",{}))+"): "+t.get("description","").split(". ")[0][:125])
        return '\n'.join(items)

def tool(action, mcp, timeout):
    kind=action["action"]
    if kind in FILE_ACTIONS:
        args=["docker","exec","-i","project","python","/opt/workspace.py"]
        data=json.dumps(action)
    elif kind=="run":
        argv=action.get("argv")
        if not allowed(argv):
            raise ValueError("Use an allowed packaging or Python test command as an argv array.")
        args=["docker","exec","project",*argv]
        data=None
    elif mcp and kind == "describe":
        return json.dumps(mcp.tools[action["name"]]["inputSchema"])
    elif mcp and (kind == "mcp" or kind in mcp.tools):
        if kind == "mcp":
            name, arguments = action["name"], action.get("arguments", {})
        else:
            name = kind
            arguments = {k: v for k, v in action.items() if k != "action"}
        call = {"name": name, "isError": None}
        mcp.calls.append(call)
        try:
            reply = mcp.call("tools/call", {"name": name, "arguments": arguments})
        except ValueError as error:
            call.update(isError=True, protocol_error=str(error))
            raise
        call["isError"] = bool(reply.get("isError", False))
        return "\n".join(x.get("text", "") for x in reply.get("content", []) if x.get("type") == "text")
    else:
        raise ValueError("unknown action")
    try:
        p=subprocess.run(args,input=data,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=min(100,timeout))
        return f"exit {p.returncode}\n"+p.stdout
    except subprocess.TimeoutExpired as e:
        return "command exceeded time limit\n"+(e.stdout or b"").decode(errors="replace")

def run(prompt, mcp, seed, limit, events):
    policy=SYSTEM
    if mcp:
        policy+='\nWheelgap MCP is available. Discover a tool with {"action":"describe","name":"tool"} or invoke {"action":"mcp","name":"tool","arguments":{...}}. Available tools:\n'+mcp.index()
    initial=[{"role":"system","content":policy},{"role":"user","content":prompt}]
    history=[]
    end=time.monotonic()+limit
    while time.monotonic()<end:
        remaining=max(1,end-time.monotonic())
        payload={"messages":initial+history[-12:],"model":"wheel-bench","seed":seed,"temperature":0.25,
                 "max_tokens":480,"response_format":{"type":"json_object"},"stream":False}
        req=urllib.request.Request(SERVER,json.dumps(payload).encode(),{"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=remaining) as stream:
            response=json.load(stream)
        message=response["choices"][0]["message"]["content"]
        record={"response":message,"usage":response.get("usage",{})}
        events.append(record)
        history.append({"role":"assistant","content":message})
        try:
            a=json.loads(message)
            if not isinstance(a,dict):
                raise ValueError("send one JSON object")
            if a.get("action")=="done":
                if not a.get("summary"):
                    raise ValueError("include a summary")
                return "done"
            observation=tool(a,mcp,max(1,end-time.monotonic()))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            observation=f"tool error: {exc}"
        record["observation"]=clipped(observation,5000)
        history.append({"role":"user","content":"Tool result:\n"+clipped(observation)})
    return "timeout"
