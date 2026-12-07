import json
import os
import pathlib
import subprocess
import sys
import time

root = pathlib.Path.cwd()
pair = int(sys.argv[1])
seed = {1: 173, 2: 271, 3: 419}[pair]
packet = root / "out"
packet.mkdir()
user = f"{os.getuid()}:{os.getgid()}"
guard = ["--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=384"]
sandbox = ["--read-only", "--tmpfs", "/tmp:rw,mode=1777", "--tmpfs", "/home/bench:rw,mode=1777", "--user", user]
git = ["git", "-c", "user.name=Benchmark", "-c", "user.email=benchmark@example.invalid"]

def cmd(args, **kw):
    return subprocess.run(args, check=True, **kw)

def docker(args, **kw):
    return cmd(["docker", *args], **kw)

def short_input(tool, args):
    keys = {"read":("filePath",), "edit":("filePath",), "write":("filePath",), "glob":("pattern",),
            "grep":("pattern",), "bash":("command",), "wheelgap_check_lockfile":("path","python","targets"),
            "wheelgap_check_package":("name","version","python","targets")}
    return {k:str(args[k])[:180] for k in keys.get(tool, ()) if k in args}

def execute(arm):
    name=f"{pair}-{arm}"
    path=root/"runs"/name
    work=path/"workspace"
    repo=root/("record-"+name+".git")
    cmd(["git","init","-q","--bare",repo])
    fixed=[*git,"--git-dir="+str(repo),"--work-tree="+str(work)]
    cmd([*fixed,"add","-A","."],cwd=work)
    cmd([*fixed,"commit","-qm","Public starting tree"],cwd=work)
    docker(["run","-d","--name","inference","--network","private",*guard,*sandbox,
            "-v",f"{root}/weights.gguf:/model/weights.gguf:ro","agent-lab","llama-server","-m","/model/weights.gguf",
            "--host","127.0.0.1","--port","19357","--alias","wheel-bench","--ctx-size","16384","--parallel","1",
            "--threads","3","--jinja","--seed",str(seed),"--temp","0.25","--no-slots","--no-webui"],stdout=subprocess.DEVNULL)
    try:
        until=time.monotonic()+80
        while subprocess.run(["docker","exec","inference","python3","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:19357/health',timeout=2).read()"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            state = subprocess.run(["docker","inspect","--format","{{.State.Status}}","inference"],capture_output=True,text=True)
            if state.stdout.strip() != "running" or time.monotonic()>until:
                subprocess.run(["docker","logs","--tail","45","inference"])
                raise RuntimeError("local model did not become ready")
            time.sleep(1)
        flags=["run","--name","coding-agent","--network","container:inference",*guard,*sandbox,
               "-v",f"{work}:/project","-v",f"{path}/prompt.txt:/input/prompt.txt:ro","-w","/project",
               "-e","HTTPS_PROXY=http://packages:3128","-e","HTTP_PROXY=http://packages:3128",
               "-e","https_proxy=http://packages:3128","-e","http_proxy=http://packages:3128",
               "-e","NO_PROXY=127.0.0.1,localhost","-e","no_proxy=127.0.0.1,localhost",
               "-e","UV_PYTHON_DOWNLOADS=never","-e","UV_INDEX_URL=https://pypi.org/simple","-e","CI=1","-e","NO_COLOR=1"]
        if arm=="wheelgap":
            flags+=["-v",f"{root}/verifier/src/wheelgap:/mcp/wheelgap:ro","-v",f"{root}/controller/wheelgap-mcp:/tools/wheelgap-mcp:ro"]
        args=["docker",*flags,"agent-lab","python3","/tools/run_opencode.py",arm,"/input/prompt.txt","/project"]
        start=time.monotonic()
        try:
            run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
            out=run.stdout;code=run.returncode
        except subprocess.TimeoutExpired as e:
            out=e.output or b"";code=124
        seconds=round(time.monotonic()-start,2)
    finally:
        subprocess.run(["docker","rm","-f","coding-agent","inference"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    events=[]
    for line in out.decode(errors="replace").splitlines():
        try: event=json.loads(line)
        except ValueError: continue
        if isinstance(event,dict):events.append(event)
    turns=[e["part"] for e in events if e.get("type")=="step_finish"]
    calls=[]
    for e in events:
        if e.get("type")=="tool_use":
            p=e["part"];state=p["state"]
            calls.append({"name":p["tool"],"status":state["status"],"input":short_input(p["tool"],state.get("input",{})),
                          "error":str(state.get("error",""))[:230]})
    errors=[e.get("error",{}).get("data",{}).get("message","")[:300] for e in events if e.get("type")=="error"]
    cmd([*fixed,"add","-A","."],cwd=work)
    patch=cmd([*fixed,"diff","--cached","--binary","HEAD"],cwd=work,stdout=subprocess.PIPE).stdout
    (packet/(name+".patch")).write_bytes(patch)
    files=cmd([*fixed,"diff","--cached","--name-only","HEAD"],cwd=work,capture_output=True,text=True).stdout.splitlines()
    result={"run":name,"seed":seed,"seconds":seconds,"exit":code,"turns":len(turns),"tools":calls,
            "model_api_usd":0,"errors":errors,"changed":files,"transcript_events":len(events),
            "token_input":sum(t.get("tokens",{}).get("input",0) for t in turns),
            "token_output":sum(t.get("tokens",{}).get("output",0) for t in turns),
            "final_text":next((e["part"].get("text","")[:900] for e in reversed(events) if e.get("type")=="text"),"")}
    (packet/(name+".json")).write_text(json.dumps(result,indent=2)+"\n")
    print("BENCH_RESULT",json.dumps(result),flush=True)

for arm in (("control","wheelgap") if pair%2 else ("wheelgap","control")):
    execute(arm)
