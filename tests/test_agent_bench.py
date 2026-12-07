import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "agent-bench" / "bench.py"
spec = importlib.util.spec_from_file_location("agent_bench", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_paired_inputs_have_no_history_and_are_independent(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", repo], check=True)
    for name in bench.INPUTS:
        path = repo / name
        if name in (*bench.APP_DIRS, "tests"):
            path.mkdir()
            path = path / "__init__.py"
        path.write_text("before", encoding="utf-8")
    git = ["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.org"]
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "start"], check=True)
    start = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    monkeypatch.setitem(bench.CASE, "start", start)
    (repo / "main.py").write_text("later fix", encoding="utf-8")
    subprocess.run([*git, "commit", "-qam", "fixed"], check=True)

    out = tmp_path / "runs"
    bench.prepare(repo, out)
    assert list(bench.schedule()) == ["1-control", "1-wheelgap", "2-wheelgap", "2-control", "3-control", "3-wheelgap"]
    assert {p.name for p in out.iterdir()} == set(bench.schedule())
    assert len({p.read_bytes() for p in out.glob("*/prompt.txt")}) == 1
    assert {p.read_text() for p in out.glob("*/workspace/main.py")} == {"before"}
    assert not list(out.rglob(".git"))
    (out / "1-control/workspace/main.py").write_text("changed", encoding="utf-8")
    assert (out / "1-wheelgap/workspace/main.py").read_text() == "before"
    with pytest.raises(ValueError, match="already exists"):
        bench.prepare(repo, out)


def test_rejects_modified_grading_inputs(tmp_path):
    (tmp_path / "Dockerfile").write_text("FROM python:3.14", encoding="utf-8")
    with pytest.raises(ValueError, match="Dockerfile"):
        bench.validate_project(tmp_path)


@pytest.mark.parametrize(
    ("source", "url", "message"),
    [
        ('path = "../vendored"', "https://files.pythonhosted.org/pkg.whl", "PyPI release"),
        ('registry = "https://pypi.org/simple"', "https://example.org/pkg.whl", "PyPI artifact"),
    ],
)
def test_requires_upstream_artifacts(tmp_path, monkeypatch, source, url, message):
    monkeypatch.setitem(bench.CASE, "protected_blobs", {})
    (tmp_path / "pyproject.toml").write_text("[tool.uv]\npackage = false\n", encoding="utf-8")
    lock = f'[[package]]\nname = "pkg"\nsource = {{ {source} }}\nwheels = [{{ url = "{url}" }}]\n'
    (tmp_path / "uv.lock").write_text(lock, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        bench.validate_project(tmp_path)


def test_report_preserves_timeouts_and_missing_data(tmp_path, capsys):
    run = tmp_path / "2-wheelgap"
    run.mkdir()
    record = {"outcome": "timeout", "turns": 7, "seconds": 900, "usd": None, "summary": "Inspected A | B.\nTimed out."}
    (run / "result.json").write_text(json.dumps(record), encoding="utf-8")
    bench.report(tmp_path)
    output = capsys.readouterr().out
    assert output.count("pending") == 5
    assert r"| 2-wheelgap | timeout | 7 | 900 | — | — | Inspected A \| B. Timed out. |" in output


@pytest.mark.parametrize(
    "overrides", [{"verified": False}, {"upstream_releases": False}, {"usd": 0.31}, {"seconds": None}]
)
def test_unqualified_success_cannot_be_scored(tmp_path, overrides):
    record = {"outcome": "fixed", "verified": True, "upstream_releases": True, "turns": 1, "seconds": 15, "usd": 0}
    path = tmp_path / "result.json"
    path.write_text(json.dumps({**record, **overrides, "summary": "Checked."}), encoding="utf-8")
    with pytest.raises(ValueError):
        bench.result_fields(path)
