FROM ghcr.io/astral-sh/uv@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d AS uv
FROM python@sha256:65a65fc7b30b06cb6df4930fd4650697cb23f4c2698ab81fc87e4b031bc36928
COPY --from=uv /uv /usr/local/bin/uv
ADD --checksum=sha256:d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c https://files.pythonhosted.org/packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl /tmp/packaging-26.3-py3-none-any.whl
RUN pip install --no-index /tmp/packaging-26.3-py3-none-any.whl && rm /tmp/*.whl \
    && apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 \
       libharfbuzz-subset0 fonts-dejavu-core fontconfig fonts-noto-color-emoji && rm -rf /var/lib/apt/lists/*
ENV HOME=/tmp/home PYTHONDONTWRITEBYTECODE=1 UV_PYTHON=/usr/local/bin/python UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_INDEX_URL=https://pypi.org/simple UV_CACHE_DIR=/tmp/uv-cache PIP_CACHE_DIR=/tmp/pip-cache
COPY pypi_proxy.py workspace.py /opt/
WORKDIR /project
