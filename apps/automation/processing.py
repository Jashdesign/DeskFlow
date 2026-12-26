"""
Scheduled automation, run every minute by Celery Beat (tasks.run_due_automation):
SLA breaches, customer reminders and automatic closing of resolved tickets.

Each due ticket is handled in its own short transaction. Its row is locked
first, as every ticket operation does, with SKIP LOCKED: a ticket that a
request or another worker is changing is left for the next run instead of
waited for. The due condition is then checked again under the lock, and the
action saves the change that ends that condition, together with its
notifications. So running twice, or on two workers at once, never repeats
an action. Emails are sent by the notification tasks after commit.
"""

import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.notifications import services as notifications
from apps.notifications.models import NotificationEvent
from apps.organizations.models import MembershipRole
from apps.platform_admin import access
from apps.tickets import services as ticket_services
from apps.tickets.models import Ticket, TicketComment, TicketStatus

from .models import TicketSLA

logger = logging.getLogger(__name__)

BATCH_SIZE = 100


def run_due_automation():
    """Process everything that is due. Returns {action: [done, failed]}."""
    now = timezone.now()
    return {
        "first_response_breaches": _process(first_response_breaches_due, _record_first_response_breach, now),
        "resolution_breaches": _process(resolution_breaches_due, _record_resolution_breach, now),
        "customer_reminders": _process(customer_reminders_due, _send_customer_reminder, now),
        "auto_closes": _process(auto_closes_due, _close_resolved_ticket, now),
    }


def _enabled(feature, plan_feature, now):
    """The feature is on, automation is on, the organisation is active and its plan includes the feature."""
    settings = "ticket__organization__automation_settings__"
    return Q(
        ticket__organization__is_active=True, **{f"{settings}is_enabled": True, f"{settings}{feature}": True}
    ) & access.plan_includes_q(plan_feature, now, "ticket__organization__")


def first_response_breaches_due(now):
    # A ticket resolved or closed without a public reply isn't waiting for one.
    return TicketSLA.objects.filter(
        _enabled("sla_enabled", "sla", now),
        first_response_due_at__lte=now,
        first_responded_at__isnull=True,
        first_response_breached_at__isnull=True,
        resolved_at__isnull=True,
    ).order_by("first_response_due_at")


def resolution_breaches_due(now):
    return TicketSLA.objects.filter(
        _enabled("sla_enabled", "sla", now),
        resolution_due_at__lte=now,
        resolved_at__isnull=True,
        resolution_breached_at__isnull=True,
    ).order_by("resolution_due_at")


def customer_reminders_due(now):
    return TicketSLA.objects.filter(
        _enabled("customer_reminders_enabled", "automation", now),
        customer_reminder_due_at__lte=now,
        customer_reminder_sent_at__isnull=True,
        ticket__status=TicketStatus.WAITING_ON_CUSTOMER,
    ).order_by("customer_reminder_due_at")


def auto_closes_due(now):
    return TicketSLA.objects.filter(
        _enabled("auto_close_enabled", "automation", now),
        auto_close_due_at__lte=now,
        ticket__status=TicketStatus.RESOLVED,
    ).order_by("auto_close_due_at")


def _due_ticket_ids(due, now):
    return list(due(now).values_list("ticket_id", flat=True)[:BATCH_SIZE])


def _process(due, action, now):
    """Run ``action`` for a batch of due tickets; returns [done, failed]."""
    done = failed = 0
    for ticket_id in _due_ticket_ids(due, now):
        try:
            with transaction.atomic():
                ticket = Ticket.objects.select_for_update(skip_locked=True).filter(pk=ticket_id).first()
                if ticket is None or not due(now).filter(ticket_id=ticket_id).exists():
                    continue
                # Every change to a TicketSLA holds its ticket's lock, which
                # this transaction now has.
                sla = TicketSLA.objects.select_for_update().get(ticket=ticket)
                action(ticket, sla, now)
            done += 1
        except Exception:
            # The transaction rolled back, so the action counts as not done
            # and is tried again on the next run. Log ids only: no content.
            failed += 1
            logger.exception("Automation %s failed for ticket %s.", action.__name__, ticket_id)
    return [done, failed]


def _record_first_response_breach(ticket, sla, now):
    sla.first_response_breached_at = now
    sla.save(update_fields=["first_response_breached_at", "updated_at"])
    if ticket.organization.automation_settings.sla_escalation_enabled:
        notifications.sla_breached(ticket, NotificationEvent.FIRST_RESPONSE_SLA_BREACHED)


def _record_resolution_breach(ticket, sla, now):
    sla.resolution_breached_at = now
    sla.save(update_fields=["resolution_breached_at", "updated_at"])
    if ticket.organization.automation_settings.sla_escalation_enabled:
        notifications.sla_breached(ticket, NotificationEvent.RESOLUTION_SLA_BREACHED)


def _send_customer_reminder(ticket, sla, now):
    sla.customer_reminder_sent_at = now
    sla.save(update_fields=["customer_reminder_sent_at", "updated_at"])
    notifications.customer_reminder(ticket, sla.customer_reminder_due_at)


def _close_resolved_ticket(ticket, sla, now):
    # A customer reply reopens a resolved ticket, so it can't still be
    # RESOLVED with a newer reply; this guards against that ever changing.
    replied = TicketComment.objects.filter(
        ticket=ticket, author__role=MembershipRole.CUSTOMER, created_at__gt=sla.resolved_at
    ).exists()
    if replied:
        sla.auto_close_due_at = None
        sla.save(update_fields=["auto_close_due_at", "updated_at"])
        return
    ticket_services.close_automatically(ticket)
