import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path("controller").resolve()))
from agent import MCP

base = Path.cwd()
rows = {}
for name in ("released", "public"):
    env = "PYTHONPATH=" + str(base / name / "src")
    client = MCP(["env", env, sys.executable, "-m", "wheelgap.mcp"])
    try:
        for case, workspace, target, version in (("vlrggapi", "vlr", "musl-aarch64", "3.15.0"), ("md2pdf", "md", "linux-x86_64", "3.15.2")):
            lock = base / workspace / "uv.lock"
            opts = {"no_dev": True} if case == "vlrggapi" else {"extras":["cli","latex"],"groups":["dev"]}
            args = {"path":str(lock), "python":version, "targets":[target], "offline":True, **opts}
            result = client.call("tools/call", {"name":"check_lockfile","arguments":args})
            message = result["content"][0]["text"]
            try:
                payload = json.loads(message)
            except ValueError:
                payload = message
            args["path"] = "uv.lock"
            row = {"arguments":args, "revision":subprocess.check_output(["git","-C",name,"rev-parse","HEAD"],text=True).strip(),"lock_sha256":hashlib.sha256(lock.read_bytes()).hexdigest(),"isError":result.get("isError",False),"result":payload}
            rows[name+"-"+case]=row
            print(name,case,row["isError"], (list(payload) if isinstance(payload,dict) else payload) ,flush=True)
            if isinstance(payload,dict):
                for key in ["targets","gaps","summary","error"]:
                    if key in payload: print(key, str(payload[key])[:800])
    finally:
        client.p.stdin.close()
        client.p.wait(timeout=10)
for case in ("vlrggapi", "md2pdf"):
    assert rows["released-" + case]["isError"] and "Python version" in rows["released-" + case]["result"]
    assert rows["public-" + case]["isError"] is False
assert {(p["name"], p["version"]) for p in rows["public-vlrggapi"]["result"]["gaps"]} == {("pydantic-core", "2.46.5"), ("selectolax", "0.4.13")}
assert "librt" in {p["name"] for p in rows["public-md2pdf"]["result"]["gaps"]}
(base/"mcp-comparison.json").write_text(json.dumps(rows,indent=2).replace(str(base / "md" / "uv.lock"),"uv.lock").replace(str(base / "vlr" / "uv.lock"),"uv.lock")+"\n")
