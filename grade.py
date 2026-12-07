import importlib.util
import json
import pathlib
import subprocess
import tempfile

root=pathlib.Path.cwd()
source=root/'upstream'
bench_file=root/'verifier/scripts/agent-bench/bench.py'
spec=importlib.util.spec_from_file_location('bench',bench_file)
bench=importlib.util.module_from_spec(spec);spec.loader.exec_module(bench)
for path in sorted((root/'submissions').rglob('*.json')):
    result=json.loads(path.read_text())
    patch=path.with_suffix('.patch')
    with tempfile.TemporaryDirectory() as td:
        target=pathlib.Path(td)
        if patch.stat().st_size==0:
            verification="unchanged failing source"; passed=False
        else:
            bench.export_source(source,bench.CASE['start'],target)
            subprocess.run(['git','-C',target,'init','-q'],check=True)
            applied=subprocess.run(['git','-C',target,'apply','--whitespace=nowarn',patch.resolve()],capture_output=True,text=True)
            if applied.returncode:
                verification="patch application failed: "+applied.stderr[-450:];passed=False
            else:
                verified=subprocess.run(['python3',bench_file,'verify',target],capture_output=True,text=True,timeout=420)
                passed=verified.returncode==0
                lines=[s for s in (verified.stdout+'\n'+verified.stderr).splitlines() if
                       'passed' in s or 'ailed to build' in s or 'rror:' in s or 'changed:' in s]
                verification=' / '.join(s[:230] for s in lines[-4:]) or str(verified.returncode)
        grade={'run':result['run'],'target_pass':passed,'verification':verification}
        print('BENCH_GRADE',json.dumps(grade),flush=True)
expected={f"{i}-{arm}" for i in range(1,4) for arm in ("control","wheelgap")}
observed={p.stem for p in (root/'submissions').rglob('*.json')}
if observed != expected:
    raise SystemExit("Missing or unexpected run summaries: "+str(sorted(observed ^ expected)))
