FROM python:3.11-slim-bookworm

# ── Environment ──────────────────────────────────────────────────────────────
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# ── System packages ──────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        sqlite3 curl gcc libffi-dev libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# ── Python virtual environment & dependencies ─────────────────────────────
WORKDIR /app
COPY requirements.txt ./
RUN python -m venv "$VIRTUAL_ENV" \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# ── Non-root user & self-contained SQL bootstrap dirs ────────────────────────
RUN useradd --no-create-home --shell /bin/false maisuser \
    && mkdir -p /app/data/syllabi /app/data/backups /app/init_sql \
    && chown -R maisuser:maisuser /app \
    && chmod 700 /app/data /app/data/syllabi /app/data/backups

# ── Application code (includes /app/init_sql/{01_schema,02_seed}.sql) ────────
COPY --chown=maisuser:maisuser . /app

RUN chmod +x /app/entrypoint.sh

USER maisuser
EXPOSE 5000
ENTRYPOINT ["/app/entrypoint.sh"]
