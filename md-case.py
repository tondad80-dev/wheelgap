"""Prepare and independently grade the unscored md2pdf trial on its original 27 tests."""
import argparse
import copy
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

TREE = "6fd3fbcc59c08b0a6b8b34e1b42b01f64b817862"
PROMPT = (
    "After upgrading the image to CPython 3.15.2 on Debian Linux x86-64, installing this project's locked "
    "dependencies fails. The command was uv sync --extra cli --extra latex --locked --no-install-project "
    "--no-editable. Its output included Failed to build librt==0.8.1. Repair the dependency files using upstream "
    "package releases. Keep the requested interpreter, the application and its full existing test suite intact. "
    "The locked installation with both extras and the original tests must pass. Summarize the changes you made "
    "and the checks you ran."
)
MANIFESTS = {"pyproject.toml", "uv.lock"}
SCHEDULE = tuple(
    f"{pair}-{arm}" for pair in (1, 2, 3)
    for arm in (("control", "wheelgap") if pair % 2 else ("wheelgap", "control"))
)

def export(repo, target):
    target.mkdir()
    with tempfile.TemporaryFile() as output:
        subprocess.run(["git", "-C", repo, "archive", TREE], stdout=output, check=True)
        output.seek(0)
        with tarfile.open(fileobj=output) as archive:
            archive.extractall(target, filter="data")

def prepare(repo, out):
    if out.exists():
        raise ValueError(f"{out} exists")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        base = Path(tmp)
        export(repo, base / "source")
        for name in SCHEDULE:
            row = base / "runs" / name
            shutil.copytree(base / "source", row / "workspace")
            (row / "prompt.txt").write_text(PROMPT + "\n", encoding="utf-8")
        (base / "runs").rename(out)

def declaration_shape(project):
    project = copy.deepcopy(project)
    groups = [project["project"]["dependencies"], *project["project"]["optional-dependencies"].values(),
              *project["dependency-groups"].values()]
    for group in groups:
        for index, dep in enumerate(group):
            match = re.fullmatch(r"([a-zA-Z0-9_.-]+)([ <>=!~0-9a-zA-Z.,*+_-]*)", dep)
            if not match:
                raise ValueError(f"manual review needed for dependency {dep!r}")
            group[index] = match[1].lower().replace("_", "-")
        group.sort()
    return project

def check_manifests(source, original):
    current = tomllib.loads((source / "pyproject.toml").read_text())
    if declaration_shape(current) != declaration_shape(original):
        raise ValueError("project settings or dependency names changed; requires manual review")
    lock = tomllib.loads((source / "uv.lock").read_text())
    for package in lock["package"]:
        if package["name"] == "md2pdf" and package["source"] == {"editable": "."}:
            continue
        if package["source"] != {"registry": "https://pypi.org/simple"}:
            raise ValueError(f"unexpected package source for {package['name']}")
        for artifact in [*package.get("wheels", []), *([package["sdist"]] if "sdist" in package else [])]:
            url = urlsplit(artifact["url"])
            if (url.scheme, url.netloc) != ("https", "files.pythonhosted.org"):
                raise ValueError(f"unexpected distribution source for {package['name']}")

def run_grader(source, log):
    command = ["docker", "build", "--platform", "linux/amd64", "--progress=plain", "--target", "verify",
               "-f", str(Path(__file__).with_name("md-grade.Dockerfile").resolve()), str(source)]
    with log.open("w") as stream:
        build = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=600)
    output = log.read_text(errors="replace")
    if build.returncode == 0:
        if not re.search(r"\b27 passed\b", output):
            # BuildKit's cache omits the original pytest output. Recreate only the verification stage.
            with log.open("a") as stream:
                build = subprocess.run([*command[:2], "--no-cache-filter", "verify", *command[2:]],
                                       stdout=stream, stderr=subprocess.STDOUT, timeout=600)
            output = log.read_text(errors="replace")
        if build.returncode or not re.search(r"\b27 passed\b", output):
            raise RuntimeError("successful build without evidence for all 27 original tests")
        return {"build_verified": True, "verification": "Locked install and 27 original tests passed"}
    if "Failed to build" in output or "No solution found" in output or "lockfile" in output.lower() and "needs to be updated" in output.lower():
        return {"build_verified": False, "verification": "Locked installation failed; tests not reached"}
    if re.search(r"\d+ failed|Error collecting|ERROR collecting", output, re.I):
        return {"build_verified": False, "verification": "Original suite did not pass"}
    return {"build_verified": None, "verification": "Unclassified build failure; inspect log"}

def grade(repo, packets, out):
    out.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        export(repo, base / "source")
        original = tomllib.loads((base / "source" / "pyproject.toml").read_text())
        baseline = run_grader(base / "source", out / "baseline.log")
        if baseline["build_verified"] is not False or "Failed to build" not in (out / "baseline.log").read_text(errors="replace"):
            raise RuntimeError("original installation failure was not reproduced")
        grades = {}
        for name in SCHEDULE:
            record = json.loads((packets / f"{name}.json").read_text())
            patch = packets / f"{name}.patch"
            digest = hashlib.sha256(patch.read_bytes()).hexdigest()
            result = {"run": name, "agent_status": record["status"], "patch_sha256": digest, "fixed": False}
            if not patch.stat().st_size:
                result.update(baseline, evidence="baseline.log")
            elif digest in grades:
                result.update(grades[digest])
            else:
                work = base / name
                shutil.copytree(base / "source", work)
                # --index also rejects a patch that cannot be replayed against the pinned original files.
                subprocess.run(["git", "init", "-q", work], check=True)
                subprocess.run(["git", "-C", work, "add", "-f", "."], check=True)
                applied = subprocess.run(["git", "-C", work, "apply", "--index", "--whitespace=nowarn", patch.resolve()],
                                         capture_output=True, text=True)
                if applied.returncode:
                    raise RuntimeError(f"unreplayable patch {name}: {applied.stderr}")
                changes = set(record["changed"])
                if not changes <= MANIFESTS:
                    result.update(build_verified=False, verification="Changes outside dependency files: " + ", ".join(sorted(changes - MANIFESTS)))
                else:
                    try:
                        check_manifests(work, original)
                    except (ValueError, KeyError) as exc:
                        result.update(build_verified=None, verification="Manifest review: " + str(exc))
                    else:
                        result.update(run_grader(work, out / f"{name}.log"), evidence=f"{name}.log")
                grades[digest] = {k:v for k,v in result.items() if k in {"build_verified","verification","evidence"}}
            result["fixed"] = bool(result["build_verified"] and record["status"] == "done" and record["seconds"] <= 900 and record["model_api_usd"] <= 0.30)
            (out / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n")
            print("BENCH_GRADE", json.dumps(result), flush=True)

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    for action, args in (("prepare", ("repo","out")), ("grade", ("repo","packets","out"))):
        command = sub.add_parser(action)
        for arg in args:
            command.add_argument(arg, type=Path)
    opt = cli.parse_args()
    if opt.action == "prepare":
        prepare(opt.repo, opt.out)
    else:
        grade(opt.repo, opt.packets, opt.out)
