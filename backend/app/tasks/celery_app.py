from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "pulseops",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.jobs"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "run-detection-every-30s": {
            "task": "app.tasks.jobs.collect_and_detect_task",
            "schedule": 30.0,
        },
        "cleanup-old-telemetry-daily": {
            "task": "app.tasks.jobs.cleanup_old_telemetry_task",
            "schedule": 86400.0,
        },
    },
)
