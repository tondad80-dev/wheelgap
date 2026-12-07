FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates git python3 python3-packaging ripgrep libgomp1 libcurl4t64 && rm -rf /var/lib/apt/lists/*
COPY bin/ /tools/
ENV PATH=/tools:/usr/bin:/bin LD_LIBRARY_PATH=/tools HOME=/home/bench
RUN /tools/llama-server --version && /tools/opencode --version && /tools/uv --version
