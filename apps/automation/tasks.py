from celery import shared_task

from . import processing


@shared_task
def run_due_automation():
    """Run every minute by Celery Beat: SLA breaches, customer reminders and automatic closing."""
    return processing.run_due_automation()
