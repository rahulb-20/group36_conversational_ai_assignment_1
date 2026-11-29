# Specialist Referral Scheduling Assistant - API image (CPU only, no model downloads)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ASSISTANT_DB=/data/assistant.db

WORKDIR /srv

# Exact versions the project was tested with
COPY requirements.lock.txt .
RUN pip install --no-cache-dir -r requirements.lock.txt

COPY app ./app
COPY data ./data

# Run as an unprivileged user; /data holds the SQLite file (mount a volume to keep it)
RUN useradd --system --uid 10001 --no-create-home assistant \
    && mkdir /data && chown assistant /data
USER assistant

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "app.interfaces.api:app", "--host", "0.0.0.0", "--port", "8000"]
