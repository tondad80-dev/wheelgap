# md2pdf on CPython 3.15.2 (outside the score)

[md2pdf#213](https://github.com/jmaupetit/md2pdf/pull/213) upgraded the Python image. Its [Debian amd64 CI job](https://github.com/jmaupetit/md2pdf/actions/runs/44333084062/job/134902380382) failed at the locked install. The project closed the upgrade without merging it. Per the [maintainer's decision](https://github.com/wheelgap/wheelgap/issues/899#issuecomment-7526860369), this case stays outside the score for upstream-accepted repairs.

| Reference on the same Python, uv and image | Locked install | Tests |
| --- | --- | --- |
| Original tree, `6fd3fbcc59c0` | Fails building dependencies including librt 0.8.1 | Never reached |
| Original tree with an independently repaired lockfile from published releases | Passes | 27/27 original tests |
| Later upstream dependency files from `b49acf6fad7c` with original source and tests | Passes | 25/27 original tests. Two CLI error messages differ |
| Entire later upstream revision, including its own tests | Passes | 27/27 of that revision's tests |

[Reference build logs](https://github.com/tondad80-dev/wheelgap/actions/runs/48029167535) · [Independent reference lockfile](https://github.com/tondad80-dev/wheelgap/blob/b289654540672c1dbe4dacf838b34ca8f7e75a25/checks/md2pdf-213.lock)

## Prepare and verify a run

Use an external working directory and a native Debian-compatible amd64 Docker builder. From the Wheelgap repository:

```sh
git init /tmp/md2pdf-source
git -C /tmp/md2pdf-source fetch --depth=1 https://github.com/jmaupetit/md2pdf.git 10b0deddfd56792b1f4347237ab0dc702cd22d58
uv run python scripts/agent-bench/bench.py prepare /tmp/md2pdf-source /tmp/md2pdf-runs --case md2pdf-213
uv run python scripts/agent-bench/bench.py verify /tmp/md2pdf-runs/1-control/workspace --case md2pdf-213 --source /tmp/md2pdf-source
```

The last command fails on the unchanged workspace. Give each agent only its workspace and prompt. The controller keeps the reference lock, Git history, other arms and verifier outside the workspace. Each of the three pairs uses the same original 27 tests. The verifier restores original sources and tests, carries only the submitted dependency manifests into the build, preserves required dependencies and test/build settings, and checks distribution sources. Review the submitted diff for any task bypass before recording a verified repair.

The pinned images use CPython 3.15.2 and uv 0.13.9. The initial install is `uv sync --extra cli --extra latex --locked --no-install-project --no-editable`. The verification stage installs the project, includes the font used by the PDF text test and runs the original suite with networking disabled. The model API cap, wall-time cap, seeds and arm order are the same as for the [14B vlrggapi runs](../vlrggapi-232/qwen-14b.md).
