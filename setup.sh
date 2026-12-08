#!/usr/bin/env bash
set -euo pipefail
sha=c1e659736d89ac1065fb495330fb824d94001974a4bfa78e7270e43476a8d940
url=https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF/resolve/d0a692ef765eefbf2fabb130b3cb2e8917e3d225/qwen2.5-coder-14b-instruct-q4_k_m.gguf
curl --fail --location --retry 2 --silent --show-error --output weights.gguf "$url"
printf '%s  weights.gguf\n' "$sha" | sha256sum --check
chmod +x llama-server
case_name=${1:-vlrggapi}
platform=linux/arm64
arch=aarch64
python_version=3.15.0
dockerfile=controller/Dockerfile
if [[ "$case_name" == md2pdf ]]; then
  platform=linux/amd64
  arch=x86_64
  python_version=3.15.2
  dockerfile=controller/md-target.Dockerfile
fi
docker build --quiet --platform "$platform" -f "$dockerfile" -t target controller
docker network create --internal private
docker run -d --name packages --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=64 --read-only target python /opt/pypi_proxy.py
docker network connect --alias packages private packages
docker run --rm --network private --read-only --tmpfs /tmp -e EXPECT_ARCH="$arch" -e EXPECT_PYTHON="$python_version" -e HTTPS_PROXY=http://packages:3128 target sh -ec '
  test "$(uname -m)" = "$EXPECT_ARCH"
  test "$(python -c "import platform; print(platform.python_version())")" = "$EXPECT_PYTHON"
  uv --version
  mkdir /tmp/probe && cd /tmp/probe
  printf "[project]\nname=\"tool-probe\"\nversion=\"0.0.1\"\nrequires-python=\">=3.15\"\ndependencies=[\"packaging==26.3\"]\n" > pyproject.toml
  uv lock && uv sync --locked --no-dev --no-install-project
  python -m pip index versions packaging > /dev/null
  python -c "import socket; s=socket.socket(); s.settimeout(2); assert s.connect_ex((\"1.1.1.1\",443)) != 0"
'
