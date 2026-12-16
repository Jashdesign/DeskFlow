"""
Celery application: background email delivery and scheduled automation.

Configuration comes from Django settings (the CELERY_* names). Start a worker
and the scheduler with:

    celery -A config worker --loglevel=info      (add --pool=solo on Windows)
    celery -A config beat --loglevel=info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("deskflow")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
