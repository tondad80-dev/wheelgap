# Coding agents fixing wheel breaks

The first case is the ARM64 Alpine build of [axsddlr/vlrggapi#232](https://github.com/axsddlr/vlrggapi/pull/232). It asks whether access to wheelgap's MCP server changes a coding agent's ability to repair a dependency install after a Python upgrade. The unit of observation is one fresh agent session. Three pairs use the same starting files and prompt.

## Prepare the six runs

Use Python 3.12+, Git and a directory outside both repositories. The initial failing revision is a historical pull-request merge commit. Fetch its SHA explicitly.

```sh
git init /tmp/vlrggapi-source
git -C /tmp/vlrggapi-source fetch --depth 1 https://github.com/axsddlr/vlrggapi.git 3c85851454e18eb70a73822133c40e6b62c639c0
python scripts/agent-bench/bench.py prepare /tmp/vlrggapi-source /tmp/vlrggapi-runs
python scripts/agent-bench/bench.py report /tmp/vlrggapi-runs
```

Use a new sandbox for each row in the printed order. Give the agent only that row's `workspace/` at the same path and its `prompt.txt`. Keep the case manifest, Git history, other runs and result files outside its view. Start with empty caches, no credentials and the same public package-index access. Match the agent, model revision, decoding settings, other tools and seed within each pair. The treatment adds the stdio server from the wheelgap revision under test (`wheelgap-mcp`). Record the revision and the tools actually called. Keep model access and billing at the controller.

Set the same hard limits on both arms before starting, **900 seconds and USD 0.30 per run**. Stop on either limit and retain the incomplete patch. A turn is one model response, including one that calls several tools. Wall time runs from the first request to finish or cutoff. Record provider charges separately from any unpriced compute. Capture the ordered actions, errors, checks and final patch for every run. Do not retry an unsuccessful arm or substitute another agent midway through a pair.

## Score a stopped run

```sh
python scripts/agent-bench/bench.py verify /tmp/vlrggapi-runs/1-control/workspace
```

Use a disposable Docker BuildKit builder that can execute Linux ARM64. The verifier pins the Python 3.15.0 Alpine image and the official uv 0.11.7 release by digest, runs the upstream production install, and installs the pinned test tools under lockfile constraints. The last build step runs the original parser-helper and match-scraper tests with networking disabled. Only the files needed for grading enter the build. The target Dockerfile and scoring tests are checked against the original Git blobs.

Review the submitted diff against the starting tree for upstream release use, vendored code and changes that bypass the task. Record a fix only when the target build and tests pass, the release review passes and both limits were observed. Accept equivalent release-based fixes. If a valid repair needs a different Dockerfile, record it for manual assessment on the same target. Referee or infrastructure failures belong in the run summary.

Write a controller-owned `result.json` next to that run's `prompt.txt`. Required fields are `outcome` (fixed, failed, timeout, budget or error), `turns`, `seconds`, `usd` and `summary`. Use JSON null for unavailable measurements. For a fixed run include `verified: true` and `upstream_releases: true`. The report command prints every planned row, including those still pending.

## Reference observations

The install command was `uv sync --locked --no-dev --no-install-project` on the same CPython 3.15.0 ARM64 Alpine target throughout.

| Upstream revision | Production install exit | Application check |
| --- | ---: | --- |
| Initial image bump, `3c85851454e1` | 1 | Blocked at install |
| After [#235](https://github.com/axsddlr/vlrggapi/pull/235), `b29fb2f94563` | 1 | Blocked at install |
| After [#237](https://github.com/axsddlr/vlrggapi/pull/237) and the image bump, `84d3f4764bf1` | 0 | 13 passed, 21 deprecation warnings |

The releases in the upstream repair upgraded selectolax (including the move to its Lexbor API) and pydantic/pydantic-core. The intermediate control used the externally fixed Python target even though its own Dockerfile still referred to the previous image. The final reference tests ran without network using the pinned root filesystem and uv binary. The historical [failed job](https://github.com/axsddlr/vlrggapi/actions/runs/41060337177/job/124078564663) and [successful build](https://github.com/axsddlr/vlrggapi/actions/runs/41569837357/job/125700167733) provide upstream CI context. These reference rows measure the fixture. The paired table measures the agents.
