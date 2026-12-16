from celery import shared_task

from . import services


@shared_task
def send_email_delivery(delivery_id):
    """Queued after the notification's transaction commits."""
    services.deliver(delivery_id)


@shared_task
def process_email_outbox():
    """Run every minute by Celery Beat: retries, expired leases and emails that were never queued."""
    return services.process_email_outbox()
