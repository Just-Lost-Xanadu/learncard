from __future__ import annotations

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "learncard",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.pipeline"],
)

celery_app.conf.update(
    task_track_started=True,
    task_time_limit=1800,
    task_soft_time_limit=1700,
    broker_connection_retry_on_startup=True,
)
