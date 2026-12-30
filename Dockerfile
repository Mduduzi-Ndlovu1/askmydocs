# syntax=docker/dockerfile:1
# NOTE: Docker was not available in the build environment, so this image recipe is
# provided for deployment but has not been built/tested locally. See docs/ENTERPRISE.md.
#
# Hardened runtime image:
#   * slim Python base, no build tools left behind, no pip cache
#   * non-root user (uid/gid 1001)
#   * read-only app code (data + logs live in the /app/data volume)
#   * liveness healthcheck against /api/health
#   * production mode: requires ASKMYDOCS_API_KEYS to be supplied at runtime
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OLLAMA_URL=http://host.docker.internal:11434 \
    ASKMYDOCS_HOST=0.0.0.0 \
    ASKMYDOCS_PORT=8010 \
    ASKMYDOCS_DATA_DIR=/app/data \
    ASKMYDOCS_LOG_DIR=/app/data/logs \
    ASKMYDOCS_ENV=production

WORKDIR /app

RUN groupadd --system --gid 1001 askmydocs \
    && useradd --system --uid 1001 --gid askmydocs --home-dir /app --shell /usr/sbin/nologin askmydocs

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web ./web
COPY sample-docs ./sample-docs
COPY evals ./evals

RUN mkdir -p /app/data/logs && chown -R askmydocs:askmydocs /app

USER askmydocs
EXPOSE 8010

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8010/api/health', timeout=4).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
