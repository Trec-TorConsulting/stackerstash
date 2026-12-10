import os

from celery import Celery
from celery.signals import task_failure

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("stackerstash")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.conf.imports = ("apps.catalog.auto_sort",)
app.autodiscover_tasks()


@app.task(name="config.celery.record_heartbeat")
def record_heartbeat_task() -> str:
    from config.metrics import record_jobs_heartbeat

    record_jobs_heartbeat()
    return "ok"


@task_failure.connect
def _on_celery_task_failure(sender=None, **kwargs):
    from config.metrics import record_celery_failure

    task_name = getattr(sender, "name", "") or "unknown"
    record_celery_failure(task_name)

