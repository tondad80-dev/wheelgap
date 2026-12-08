#!/usr/bin/env bash
set -euo pipefail
git init -q verifier
git -C verifier fetch -q --depth=1 https://github.com/wheelgap/wheelgap.git "$VERIFIER"
git -C verifier checkout -q FETCH_HEAD -- src/wheelgap
git init -q upstream
git -C upstream fetch -q --depth=1 https://github.com/jmaupetit/md2pdf.git 10b0deddfd56792b1f4347237ab0dc702cd22d58
test "$(git -C upstream rev-parse 'FETCH_HEAD^{tree}')" = 6fd3fbcc59c08b0a6b8b34e1b42b01f64b817862
