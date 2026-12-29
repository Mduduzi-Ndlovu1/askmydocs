# NOTE: Docker was not available in the build environment, so this file is provided
# for convenience and has not been built/tested locally. Ollama runs on the host.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web ./web
COPY sample-docs ./sample-docs
COPY evals ./evals

ENV OLLAMA_URL=http://host.docker.internal:11434 \
    ASKMYDOCS_HOST=0.0.0.0 \
    ASKMYDOCS_PORT=8010 \
    ASKMYDOCS_DATA_DIR=/app/data

EXPOSE 8010
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
