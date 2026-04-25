# syntax=docker/dockerfile:1.7

# ── Stage 1: Dependency builder ───────────────────────────────────────────────
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_SYSTEM_PYTHON=1

RUN pip install uv

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src

# Non-editable install → package lands in site-packages (no /src needed at runtime)
RUN uv pip install --system ".[eval]"

# ── Stage 2: Production image ─────────────────────────────────────────────────
FROM python:3.11-slim AS production
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/models_cache \
    PORT=8000

WORKDIR /app

# Copy only installed packages from builder (no build tools, no uv)
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Application code & data
COPY apps ./apps
COPY eval ./eval
COPY data/benchmarks ./data/benchmarks

# Non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" \
      || exit 1

# 2 workers for production; set WEB_CONCURRENCY env var to override
CMD ["sh", "-c", "uvicorn apps.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2}"]
