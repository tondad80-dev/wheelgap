#!/usr/bin/env bash
set -euo pipefail
git init -q verifier
git -C verifier fetch -q --depth=1 https://github.com/wheelgap/wheelgap.git "$VERIFIER"
git -C verifier checkout -q FETCH_HEAD -- scripts/agent-bench src/wheelgap
git init -q upstream
git -C upstream fetch -q https://github.com/axsddlr/vlrggapi.git 61a77c8098cfe63e2cb57c14e0152e00b4df4021 refs/pull/232/head
tree=$(git -C upstream merge-tree --write-tree 61a77c8098cfe63e2cb57c14e0152e00b4df4021 ea2ccb5d588dd464c9126686661d4108aa0b8646)
test "$tree" = 0200ae264de54a80aa6e4d36401fbbab2a687635
