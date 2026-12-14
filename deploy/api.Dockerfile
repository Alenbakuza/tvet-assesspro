# API (with the in-process scheduler) and migrations share one image. Build context: ./backend
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
# WeasyPrint (statements of results, mark sheets) needs Pango.
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev && useradd --system --uid 10001 assess && mkdir -p /data/files && chown assess /data/files
ENV PATH="/app/.venv/bin:$PATH" FILE_STORAGE_DIR=/data/files
USER assess
EXPOSE 8000
# One process: the scheduler runs inside the API (RUN_SCHEDULER_IN_API), so more workers would repeat jobs.
CMD ["uvicorn", "assess.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
