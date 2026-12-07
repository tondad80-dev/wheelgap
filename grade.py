"""Reapply each retained patch and invoke the independent ARM64 verifier."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

root=Path.cwd()
bench_file=root/"verifier/scripts/agent-bench/bench.py"
spec=importlib.util.spec_from_file_location("bench",bench_file)
bench=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
packet=root/"submissions"
grade_dir=root/"graded"
grade_dir.mkdir(exist_ok=True)
missing=[]
for name in bench.schedule():
    record=packet/(name+".json")
    patch=packet/(name+".patch")
    if not record.is_file() or not patch.is_file():
        missing.append(name)
        continue
    arm=json.loads(record.read_text())
    grade={"run":name,"agent_status":arm["status"],"fixed":False,"patch_sha256":hashlib.sha256(patch.read_bytes()).hexdigest()}
    if not patch.stat().st_size:
        grade["verification"]="Unchanged known-failing starting tree"
    else:
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            bench.export_source(root/"upstream",bench.CASE["start_tree"],work)
            subprocess.run(["git","init","-q",work],check=True)
            apply=subprocess.run(["git","-C",work,"apply","--whitespace=nowarn",patch.resolve()],capture_output=True,text=True)
            if apply.returncode:
                raise RuntimeError(f"unreplayable patch {name}: {apply.stderr}")
            with (grade_dir/(name+".log")).open("w") as log:
                done=subprocess.run(["python3",bench_file,"verify",work],stdout=log,stderr=subprocess.STDOUT,timeout=600)
            grade["fixed"]=done.returncode==0
            grade["verification"]="Locked install and 13 protected tests passed" if done.returncode==0 else f"Verifier exit {done.returncode}; see {name}.log"
    (grade_dir/(name+".json")).write_text(json.dumps(grade,indent=2)+"\n")
    print("BENCH_GRADE",json.dumps(grade),flush=True)
if missing:
    raise SystemExit("Missing attempts: "+", ".join(missing))
