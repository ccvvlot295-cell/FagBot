# ── Build stage ──────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

# Install deps into a separate prefix so the final image stays clean
RUN apt-get update && apt-get install -y --no-install-recommends gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Runtime stage ────────────────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy source code (locales/ and webapp/ are included via COPY .)
COPY . .

# Persistent disk will be mounted at /data by Render; pre-create the
# directory so the container starts cleanly even without the mount.
RUN mkdir -p /data

# Non-root user — required by many security policies and Render best practices
RUN useradd -m -u 1000 botuser && chown -R botuser:botuser /app /data
USER botuser

# ── Runtime defaults (overridden by Render Environment Variables) ────
ENV DATABASE_PATH=/data/quiz.db \
    PORT=8000 \
    LOG_LEVEL=INFO \
    SELF_PING_ENABLED=true \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/ping')" || exit 1

CMD ["python", "-m", "bot.main"]
