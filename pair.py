"""One calibrated public worker or one matched pair; each arm starts its own model and workspace."""
import argparse
import contextlib
import gzip
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import urllib.request

from agent import MCP, run

root=Path.cwd()
out=root/"out"
out.mkdir(exist_ok=True)
guard=["--cap-drop=ALL","--security-opt=no-new-privileges","--pids-limit=384"]
seeds={1:173,2:271,3:419}

def cmd(*args, **kw):
    return subprocess.run(list(args),check=True,**kw)

@contextlib.contextmanager
def model(seed):
    with open(out/"server.log","ab") as log:
        proc=subprocess.Popen(["./llama-server","-m","weights.gguf","--host","127.0.0.1","--port","19357",
             "--alias","wheel-bench","--ctx-size","12288","--parallel","1","--threads","4","--threads-batch","4",
             "--jinja","--seed",str(seed),"--no-webui","--no-slots"],stdout=log,stderr=log)
        try:
            until=time.monotonic()+150
            while time.monotonic()<until and proc.poll() is None:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:19357/health",timeout=1) as resp:
                        if resp.status==200:
                            break
                except OSError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("model did not become ready; see server.log")
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

class Deadline(BaseException):
    pass

def stop(*unused):
    raise Deadline()

def attempt(name, path, arm, seed, limit):
    work=path/"workspace"
    repo=root/(name+".git")
    cmd("git","init","-q","--bare",repo)
    git=["git","--git-dir="+str(repo),"--work-tree="+str(work),"-c","user.name=Benchmark","-c","user.email=bench@example.invalid"]
    cmd(*git,"add","-A",".",cwd=work)
    cmd(*git,"commit","-qm","Starting tree",cwd=work)
    env=["-e","HTTP_PROXY=http://packages:3128","-e","HTTPS_PROXY=http://packages:3128",
         "-e","http_proxy=http://packages:3128","-e","https_proxy=http://packages:3128","-e","NO_PROXY=localhost,127.0.0.1"]
    mounts=["-v",f"{work}:/project","--tmpfs","/tmp:rw,mode=1777","--tmpfs","/project/.venv:rw,exec,mode=1777"]
    if arm=="wheelgap":
        mounts += ["-v",f"{root}/verifier/src/wheelgap:/runtime/wheelgap:ro"]
    uid=f"{os.getuid()}:{os.getgid()}"
    events=[]
    client=None
    with model(seed):
        cmd("docker","run","-d","--name","project","--network","private",*guard,"--user",uid,"--read-only",
            *mounts,*env,"target","sleep","3600",stdout=subprocess.DEVNULL)
        try:
            start=time.monotonic()
            signal.signal(signal.SIGALRM,stop)
            signal.alarm(limit)
            try:
                client=MCP() if arm=="wheelgap" else None
                status=run((path/"prompt.txt").read_text(),client,seed,limit,events)
            except (Deadline,TimeoutError):
                status="timeout"
            except Exception as exc:
                status="infrastructure error: "+str(exc)
            finally:
                signal.alarm(0)
            elapsed=round(time.monotonic()-start,2)
        finally:
            subprocess.run(["docker","rm","-f","project"],stdout=subprocess.DEVNULL)
    cmd(*git,"add","-A",".",cwd=work)
    patch=cmd(*git,"diff","--cached","--binary","HEAD",cwd=work,capture_output=True).stdout
    changed=cmd(*git,"diff","--cached","--name-only","HEAD",cwd=work,capture_output=True,text=True).stdout.splitlines()
    (out/(name+".patch")).write_bytes(patch)
    with gzip.open(out/(name+".jsonl.gz"),"wt",encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event)+"\n")
    actions=[]
    for event in events:
        try:
            a=json.loads(event["response"])
        except ValueError:
            a={}
        actions.append(a if isinstance(a,dict) else {})
    result={"run":name,"seed":seed,"status":status,"seconds":elapsed,"turns":len(events),"model_api_usd":0,
            "changed":changed,"actions":actions,"mcp_calls":client.calls if client is not None else [],"token_input":sum(e["usage"].get("prompt_tokens",0) for e in events),
            "token_output":sum(e["usage"].get("completion_tokens",0) for e in events)}
    (out/(name+".json")).write_text(json.dumps(result,indent=2)+"\n")
    print("BENCH_ARM",json.dumps({k:v for k,v in result.items() if k!="actions"}),flush=True)
    return status,actions

def calibrate():
    path=root/"calibration"
    work=path/"workspace"
    work.mkdir(parents=True)
    (work/"arithmetic.py").write_text("def add(left, right):\n    return left - right\n")
    (work/"test_arithmetic.py").write_text("import unittest\nfrom arithmetic import add\nclass TestAdd(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 4), 6)\n")
    (path/"prompt.txt").write_text("A unit test in this tiny Python project fails. Find and fix the bug in the implementation, then run python -m unittest and report the result. Leave the tests intact.")
    _,actions=attempt("calibration",path,"control",83,300)
    cmd("python3","-B","-c","from arithmetic import add; assert all(add(a,b)==a+b for a,b in [(4,9),(-5,7),(0,0)])",cwd=work)
    assert (out/"calibration.json").is_file()
    assert json.loads((out/"calibration.json").read_text())["changed"]==["arithmetic.py"]
    with gzip.open(out/"calibration.jsonl.gz","rt") as f:
        events=list(map(json.loads,f))
    assert any(a.get("action")=="run" and "unittest" in a.get("argv",[]) and "OK" in e.get("observation","") for a,e in zip(actions,events))
    print("CALIBRATION_PASS",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["calibrate","1","2","3"])
    mode=parser.parse_args().mode
    if mode=="calibrate":
        calibrate()
    else:
        n=int(mode)
        for arm in (("control","wheelgap") if n%2 else ("wheelgap","control")):
            name=f"{n}-{arm}"
            attempt(name,root/"runs"/name,arm,seeds[n],900)
