import os
from celery import Celery

broker = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0")
backend = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/1")

celery = Celery("notification_worker", broker=broker, backend=backend)
celery.conf.update(
    task_track_started=True,
    task_time_limit=60,
    worker_send_task_events=True,
)