FROM python:3.15.0-alpine@sha256:48e36f31b62575b7ce08dc0e05769ac944baf8073b0f96c04bb1b2d1595a91bc
ADD --checksum=sha256:46647dc16cbb7d6700f762fdd7a67d220abe18570914732bc310adc91308d272 https://github.com/astral-sh/uv/releases/download/0.11.7/uv-aarch64-unknown-linux-musl.tar.gz /tmp/uv.tgz
ADD --checksum=sha256:d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c https://files.pythonhosted.org/packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl /tmp/packaging-26.3-py3-none-any.whl
RUN tar -xz -C /usr/local/bin --strip-components=1 -f /tmp/uv.tgz uv-aarch64-unknown-linux-musl/uv \
    && pip install --no-index /tmp/packaging-26.3-py3-none-any.whl && rm /tmp/uv.tgz /tmp/*.whl
ENV HOME=/tmp/home PYTHONDONTWRITEBYTECODE=1 UV_PYTHON=/usr/local/bin/python UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_INDEX_URL=https://pypi.org/simple UV_CACHE_DIR=/tmp/uv-cache PIP_CACHE_DIR=/tmp/pip-cache
COPY pypi_proxy.py /opt/pypi_proxy.py
WORKDIR /project
COPY workspace.py /opt/workspace.py
