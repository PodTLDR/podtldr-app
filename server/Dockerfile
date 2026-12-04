# One image, no state on disk. Deployed to Cloud Run as linux/amd64 by deploy/cloudrun.sh.
# Local build: docker build -t summarizer-mcp server/
FROM python:3.15-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable
# Start-up imports about a thousand modules, and on Cloud Run each file read costs milliseconds.
# Packing the standard library and the pure-Python packages into two zip archives halves the start.
COPY deploy/zip_imports.py /tmp/zip_imports.py
RUN /app/.venv/bin/python /tmp/zip_imports.py /app/.venv

FROM python:3.15-slim
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/.venv/stdlib.zip PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 PORT=8780
USER 10001
EXPOSE 8780
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8780\")}/health', timeout=2)"]
CMD ["python", "-m", "summarizer_mcp"]
