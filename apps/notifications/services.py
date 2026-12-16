"""
Notifications: who hears about which ticket event, and email delivery.

Ticket services call the event functions below inside their own transaction,
so a notification, its EmailDelivery and the ticket change are saved
together or not at all. The email is queued for a Celery worker only after
that transaction commits; the outbox task (every minute) sends anything that
could not be queued or failed earlier.

Delivery is at least once: if a worker dies after the mail server accepted
a message but before the delivery was marked SENT, the message is sent again
once its lease runs out. Records are never duplicated: each event and
recipient has one Notification (idempotency key), and each Notification at
most one EmailDelivery.
"""

import logging
from datetime import timedelta
from functools import partial
from smtplib import SMTPRecipientsRefused, SMTPResponseException

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.organizations.models import Membership, MembershipRole
from apps.tickets.models import TicketEvent, TicketStatus

from .models import EmailDelivery, EmailDeliveryStatus, Notification, NotificationEvent, NotificationPreference

logger = logging.getLogger(__name__)

MAX_EMAIL_ATTEMPTS = 5
FIRST_RETRY_DELAY = timedelta(minutes=1)
MAX_RETRY_DELAY = timedelta(hours=1)
# How long a claimed email may stay SENDING before another worker may retry
# it. Longer than the Celery task time limit.
SENDING_LEASE = timedelta(minutes=10)
OUTBOX_BATCH_SIZE = 100
FINISHED_STATUSES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)


def notify(recipients, *, ticket, event, title, message, key, actor=None):
    """
    Notify each of ``recipients`` (Memberships) about ``ticket``, once per
    ``key``. Skips inactive memberships and accounts, members of other
    organisations and ``actor`` (nobody is told about their own action), and
    follows each recipient's channel preferences. Call it inside the
    transaction that makes the change.
    """
    memberships = {
        membership.pk: membership
        for membership in recipients
        if membership is not None
        and membership != actor
        and membership.organization_id == ticket.organization_id
        and membership.is_active
        and membership.user.is_active
    }
    preferences = {
        preference.membership_id: preference
        for preference in NotificationPreference.objects.filter(membership_id__in=memberships)
    }
    idempotency_key = f"{event}:{ticket.pk}:{key}"
    delivery_ids = []
    for membership in memberships.values():
        preference = preferences.get(membership.pk) or NotificationPreference()
        if not (preference.in_app_enabled or preference.email_enabled):
            continue
        notification, created = Notification.objects.get_or_create(
            recipient=membership,
            idempotency_key=idempotency_key,
            defaults={
                "ticket": ticket,
                "event_type": event,
                "title": title,
                "message": message,
                "in_app": preference.in_app_enabled,
            },
        )
        if created and preference.email_enabled:
            delivery = EmailDelivery.objects.create(notification=notification, next_attempt_at=timezone.now())
            delivery_ids.append(delivery.pk)
    if delivery_ids:
        transaction.on_commit(partial(_queue_deliveries, delivery_ids))


def _queue_deliveries(delivery_ids):
    # Imported here because the tasks module imports this one.
    from .tasks import send_email_delivery

    for position, delivery_id in enumerate(delivery_ids):
        try:
            send_email_delivery.delay(delivery_id)
        except Exception:
            # Redis may be down. The deliveries are saved as PENDING, so the
            # outbox task sends them later, and the API request that caused
            # them still succeeds without waiting on Redis once per email.
            logger.warning(
                "Could not queue email deliveries %s; the outbox task will send them.",
                delivery_ids[position:],
                exc_info=True,
            )
            return


# --- Ticket events ---------------------------------------------------------


def ticket_created(ticket):
    """
    Tell the admins about a new unassigned ticket. A ticket that automation
    assigned on creation was already announced to its assignee instead.
    """
    if ticket.assigned_to_id is not None:
        return
    notify(
        _admins(ticket.organization_id),
        ticket=ticket,
        event=NotificationEvent.TICKET_CREATED,
        key="created",
        actor=ticket.customer,
        title=f"New ticket #{ticket.number}",
        message=f"{_customer_name(ticket)} opened ticket #{ticket.number}: {ticket.subject}",
    )


def ticket_changed(ticket, actor, history):
    """
    Notify about the assignee and status changes in ``history`` (the
    TicketHistory entries just saved). ``actor`` is None for automation.
    """
    for entry in history:
        if entry.event == TicketEvent.ASSIGNEE_CHANGED:
            _assignment_changed(ticket, actor, entry)
        elif entry.event == TicketEvent.STATUS_CHANGED:
            _status_changed(ticket, actor, entry)


def _assignment_changed(ticket, actor, entry):
    if ticket.assigned_to_id is None:
        return
    reassigned = bool(entry.old_value)
    verb = "reassigned" if reassigned else "assigned"
    notify(
        [ticket.assigned_to],
        ticket=ticket,
        event=NotificationEvent.TICKET_REASSIGNED if reassigned else NotificationEvent.TICKET_ASSIGNED,
        key=f"history-{entry.pk}",
        actor=actor,
        title=f"Ticket #{ticket.number} {verb} to you",
        message=f"Ticket #{ticket.number} ({ticket.subject}) was {verb} to you.",
    )


def _status_changed(ticket, actor, entry):
    number, subject = ticket.number, ticket.subject
    reopened = entry.old_value in FINISHED_STATUSES and entry.new_value not in FINISHED_STATUSES
    new_status = entry.new_value

    if actor is None:
        # Automation only ever changes a status by closing a resolved ticket.
        event, title, message = (
            NotificationEvent.TICKET_AUTO_CLOSED,
            f"Ticket #{number} closed automatically",
            f"Your ticket #{number} ({subject}) was closed because it stayed resolved without a reply. "
            "Open a new ticket if you need more help.",
        )
        recipients = [ticket.customer]
    elif actor.role == MembershipRole.CUSTOMER:
        customer = _customer_name(ticket)
        if new_status == TicketStatus.CLOSED:
            event, title, message = (
                NotificationEvent.TICKET_CLOSED,
                f"Ticket #{number} closed by the customer",
                f"{customer} closed ticket #{number}: {subject}",
            )
        elif reopened:
            event, title, message = (
                NotificationEvent.TICKET_REOPENED,
                f"Ticket #{number} reopened",
                f"{customer} reopened ticket #{number}: {subject}",
            )
        else:
            # A reply moved the ticket from waiting to open; the reply itself
            # is what the staff are told about.
            return
        recipients = _responsible_staff(ticket)
    else:
        if new_status == TicketStatus.RESOLVED:
            event, title, message = (
                NotificationEvent.TICKET_RESOLVED,
                f"Ticket #{number} resolved",
                f"Your ticket #{number} ({subject}) was marked resolved. Reply to it if you still need help.",
            )
        elif new_status == TicketStatus.CLOSED:
            event, title, message = (
                NotificationEvent.TICKET_CLOSED,
                f"Ticket #{number} closed",
                f"Your ticket #{number} ({subject}) was closed.",
            )
        elif reopened:
            event, title, message = (
                NotificationEvent.TICKET_REOPENED,
                f"Ticket #{number} reopened",
                f"Your ticket #{number} ({subject}) was reopened.",
            )
        else:
            label = TicketStatus(new_status).label
            event, title, message = (
                NotificationEvent.TICKET_STATUS_CHANGED,
                f"Ticket #{number} is now {label.lower()}",
                f"The status of your ticket #{number} ({subject}) changed to {label.lower()}.",
            )
        recipients = [ticket.customer]

    notify(
        recipients, ticket=ticket, event=event, key=f"history-{entry.pk}", actor=actor, title=title, message=message
    )


def comment_added(ticket, comment):
    """
    A customer's reply goes to the responsible staff, a staff reply to the
    customer. Internal notes notify nobody, so neither their text nor their
    existence can reach a customer.
    """
    if comment.is_internal:
        return
    number = ticket.number
    if comment.author.role == MembershipRole.CUSTOMER:
        recipients = _responsible_staff(ticket)
        event = NotificationEvent.CUSTOMER_REPLIED
        title = f"New reply on ticket #{number}"
        message = f"{_customer_name(ticket)} replied to ticket #{number}: {ticket.subject}"
    else:
        recipients = [ticket.customer]
        event = NotificationEvent.SUPPORT_REPLIED
        title = f"New reply on your ticket #{number}"
        message = f"The support team replied to your ticket #{number} ({ticket.subject})."
    notify(
        recipients,
        ticket=ticket,
        event=event,
        key=f"comment-{comment.pk}",
        actor=comment.author,
        title=title,
        message=message,
    )


def sla_breached(ticket, event):
    """Escalate a missed SLA deadline to the assignee and the admins."""
    if event == NotificationEvent.FIRST_RESPONSE_SLA_BREACHED:
        target = "first-response"
    else:
        target = "resolution"
    notify(
        [ticket.assigned_to, *_admins(ticket.organization_id)],
        ticket=ticket,
        event=event,
        key="breach",
        title=f"Ticket #{ticket.number} missed its {target} SLA",
        message=f"Ticket #{ticket.number} ({ticket.subject}) passed its {target} deadline.",
    )


def customer_reminder(ticket, due_at):
    """Remind the customer once per waiting period, identified by its due time."""
    notify(
        [ticket.customer],
        ticket=ticket,
        event=NotificationEvent.CUSTOMER_REMINDER,
        key=f"due-{due_at.timestamp():.6f}",
        title=f"Ticket #{ticket.number} is waiting for your reply",
        message=(
            f"The support team is waiting for your reply on ticket #{ticket.number} ({ticket.subject}). "
            "Reply to it so they can continue helping you."
        ),
    )


def _admins(organization_id):
    return Membership.objects.filter(
        organization_id=organization_id, role=MembershipRole.ADMIN, is_active=True, user__is_active=True
    ).select_related("user")


def _responsible_staff(ticket):
    """The ticket's assignee, or the admins while it has no (active) assignee."""
    assignee = ticket.assigned_to
    if assignee is not None and assignee.is_active and assignee.user.is_active:
        return [assignee]
    return list(_admins(ticket.organization_id))


def _customer_name(ticket):
    return ticket.customer.user.get_full_name() or "A customer"


# --- Email delivery --------------------------------------------------------


def deliver(delivery_id):
    """
    Send one outbox email if it is due and no other worker has it. Returns
    the delivery's new status, or None if there was nothing to do.

    The delivery is claimed in a short transaction and the email is sent
    after it commits, so no database transaction stays open while talking to
    the mail server.
    """
    delivery = _claim(delivery_id)
    if delivery is None:
        return None
    recipient = delivery.notification.recipient
    if not (recipient.is_active and recipient.user.is_active):
        return _finish(delivery, EmailDeliveryStatus.FAILED, "The recipient's membership or account is inactive.")
    try:
        _send(delivery.notification)
    except Exception as exc:
        return _record_failure(delivery, exc)
    return _finish(delivery, EmailDeliveryStatus.SENT)


def process_email_outbox(limit=OUTBOX_BATCH_SIZE):
    """Send due emails: new ones that were never queued, retries and expired leases."""
    due = (
        EmailDelivery.objects.filter(
            status__in=[EmailDeliveryStatus.PENDING, EmailDeliveryStatus.SENDING],
            next_attempt_at__lte=timezone.now(),
        )
        .order_by("next_attempt_at")
        .values_list("pk", flat=True)[:limit]
    )
    return sum(deliver(delivery_id) is not None for delivery_id in list(due))


def retry_failed_deliveries(deliveries):
    """Give FAILED deliveries a fresh set of attempts. Returns how many were queued."""
    with transaction.atomic():
        ids = list(deliveries.filter(status=EmailDeliveryStatus.FAILED).values_list("pk", flat=True))
        now = timezone.now()
        EmailDelivery.objects.filter(pk__in=ids, status=EmailDeliveryStatus.FAILED).update(
            status=EmailDeliveryStatus.PENDING, attempt_count=0, next_attempt_at=now, updated_at=now
        )
        transaction.on_commit(partial(_queue_deliveries, ids))
    return len(ids)


def _claim(delivery_id):
    now = timezone.now()
    with transaction.atomic():
        # SKIP LOCKED: if another worker is claiming this row right now, let
        # it have the row instead of waiting and sending it a second time.
        delivery = (
            EmailDelivery.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related(
                "notification__recipient__user", "notification__recipient__organization", "notification__ticket"
            )
            .filter(
                pk=delivery_id,
                status__in=[EmailDeliveryStatus.PENDING, EmailDeliveryStatus.SENDING],
                next_attempt_at__lte=now,
            )
            .first()
        )
        if delivery is None:
            return None
        delivery.status = EmailDeliveryStatus.SENDING
        delivery.attempt_count += 1
        delivery.next_attempt_at = now + SENDING_LEASE
        delivery.save(update_fields=["status", "attempt_count", "next_attempt_at", "updated_at"])
    return delivery


def _send(notification):
    recipient = notification.recipient
    context = {
        "notification": notification,
        "organization": recipient.organization,
        "recipient_name": recipient.user.first_name,
        "ticket_url": _ticket_url(notification),
    }
    subject = render_to_string("notifications/emails/notification_subject.txt", context)
    # Django rejects email subjects that contain newlines.
    subject = "".join(subject.splitlines()).strip()
    body = render_to_string("notifications/emails/notification_body.txt", context)
    send_mail(subject, body, from_email=None, recipient_list=[recipient.user.email])


def _ticket_url(notification):
    """The ticket's page: the customer portal for customers, the staff app for employees."""
    ticket, recipient = notification.ticket, notification.recipient
    if ticket is None:
        return ""
    organization = recipient.organization
    if recipient.role == MembershipRole.CUSTOMER:
        base = organization.portal_url.rstrip("/")
    else:
        base = f"{settings.FRONTEND_URL.rstrip('/')}/organizations/{organization.slug}"
    return f"{base}/tickets/{ticket.number}/"


def _record_failure(delivery, exc):
    error = f"{type(exc).__name__}: {exc}"[:1000]
    # 5xx answers and refused recipients won't change by retrying.
    permanent = isinstance(exc, SMTPRecipientsRefused) or (
        isinstance(exc, SMTPResponseException) and exc.smtp_code >= 500
    )
    # Logs name the delivery and the error type only: never addresses or content.
    if permanent or delivery.attempt_count >= MAX_EMAIL_ATTEMPTS:
        logger.error(
            "Email delivery %s failed after %s attempt(s) (%s); giving up.",
            delivery.pk, delivery.attempt_count, type(exc).__name__,
        )
        return _finish(delivery, EmailDeliveryStatus.FAILED, error)
    delay = min(FIRST_RETRY_DELAY * 2 ** (delivery.attempt_count - 1), MAX_RETRY_DELAY)
    logger.warning(
        "Email delivery %s attempt %s failed (%s); retrying in %s.",
        delivery.pk, delivery.attempt_count, type(exc).__name__, delay,
    )
    now = timezone.now()
    _owned(delivery).update(
        status=EmailDeliveryStatus.PENDING, next_attempt_at=now + delay, last_error=error, updated_at=now
    )
    return EmailDeliveryStatus.PENDING


def _finish(delivery, status, error=""):
    now = timezone.now()
    updates = {"status": status, "next_attempt_at": None, "last_error": error, "updated_at": now}
    if status == EmailDeliveryStatus.SENT:
        updates["sent_at"] = now
    _owned(delivery).update(**updates)
    return status


def _owned(delivery):
    # Only the worker that made this attempt may record its outcome, even if
    # its lease ran out and another worker took over meanwhile.
    return EmailDelivery.objects.filter(
        pk=delivery.pk, status=EmailDeliveryStatus.SENDING, attempt_count=delivery.attempt_count
    )
