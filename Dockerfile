FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_THREAD_LIMIT=1 \
    DOCMIND_DB=/data/docmind.sqlite3

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

# Copy only application code: never package .env, local records or virtualenv.
COPY app.py engine.py confidence.py ./
COPY static/ ./static/

RUN useradd --uid 10001 --create-home docmind \
    && mkdir -p /data \
    && chown docmind:docmind /data
USER docmind

# Render injects PORT. Free hosting uses temporary SQLite storage in /data.
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000}"]
