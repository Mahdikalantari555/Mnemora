# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    MNEMORA_DB=/data/memory.sqlite3

ARG MNEMORA_EXTRAS=mcp
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY mnemora ./mnemora
RUN pip install --no-cache-dir ".[${MNEMORA_EXTRAS}]"
COPY app ./app

RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data
USER appuser
WORKDIR /data
EXPOSE 8501

CMD ["python", "-m", "mnemora", "serve"]
