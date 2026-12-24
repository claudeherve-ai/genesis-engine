# Genesis Engine
# Meta-agent factory — AI that builds AI
FROM python:3.11-slim AS runtime

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system genesis \
    && useradd --system --gid genesis --home-dir /app genesis

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY genesis/ genesis/
COPY pyproject.toml .
RUN python -m compileall -q genesis
RUN pip install -e . --no-deps

RUN chown -R genesis:genesis /app
USER genesis

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "genesis.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
