FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Celery default ports are not needed to be exposed, worker runs headless

# Healthcheck calls a lightweight Celery ping via python one-liner
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD python -c "from celery_app import celery; import sys; sys.exit(0 if celery.control.ping(timeout=2) else 1)"

ENV CELERY_BROKER_URL=amqp://guest:guest@rabbitmq:5672// \
    CELERY_RESULT_BACKEND=redis://redis:6379/1

CMD ["celery", "-A", "tasks", "worker", "--loglevel=info", "--hostname=notification@%h"]

