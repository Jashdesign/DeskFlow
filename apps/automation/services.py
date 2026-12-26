"""
Automation that runs inside ticket operations: settings, category-based
assignment and the timers kept on TicketSLA. Ticket services call these
while they hold the ticket's row lock. The scheduled side (SLA breaches,
reminders, automatic closing) is in processing.py.

All times are calendar time in UTC: there are no business hours, weekends or
holidays in V1. Features the organisation's plan doesn't include stay off,
whatever its settings say.
"""

from datetime import timedelta

from django.utils import timezone

from apps.organizations.models import EMPLOYEE_ROLES
from apps.platform_admin import access
from apps.tickets.models import TicketStatus

from .models import CategoryAssignmentRule, OrganizationAutomationSettings, TicketSLA

FINISHED_STATUSES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)


def settings_for(organization):
    """The organisation's settings, created with the defaults on first use."""
    automation_settings, _ = OrganizationAutomationSettings.objects.get_or_create(organization=organization)
    return automation_settings


def auto_assignee(ticket, automation_settings):
    """
    The active employee that the ticket's category is assigned to, or None.
    Assignees who were deactivated (or moved to another role) since the rule
    was made are skipped, and the ticket stays unassigned.
    """
    if not (automation_settings.is_enabled and automation_settings.category_auto_assignment_enabled):
        return None
    if ticket.category_id is None or not access.plan_includes(ticket.organization_id, "automation"):
        return None
    rule = (
        CategoryAssignmentRule.objects.filter(
            organization_id=ticket.organization_id,
            category_id=ticket.category_id,
            is_active=True,
            assignee__organization_id=ticket.organization_id,
            assignee__role__in=EMPLOYEE_ROLES,
            assignee__is_active=True,
            assignee__user__is_active=True,
        )
        .select_related("assignee__user")
        .first()
    )
    return rule.assignee if rule else None


def start_tracking(ticket, automation_settings):
    """Create a new ticket's TicketSLA, with deadlines counted from its creation."""
    sla = TicketSLA(ticket=ticket)
    if (
        automation_settings.is_enabled
        and automation_settings.sla_enabled
        and access.plan_includes(ticket.organization_id, "sla")
    ):
        created_at = ticket.created_at
        sla.first_response_due_at = created_at + timedelta(minutes=automation_settings.first_response_sla_minutes)
        sla.resolution_due_at = created_at + timedelta(minutes=automation_settings.resolution_sla_minutes)
    sla.save()


def record_status_change(ticket, *, automatic=False):
    """
    Start and stop the timers for the ticket's new status.

    - RESOLVED or CLOSED stops the resolution SLA; reopening clears that
      again. The deadline itself never moves: reopening doesn't restart the
      resolution clock.
    - Each WAITING_ON_CUSTOMER period gets its own reminder deadline.
    - Each RESOLVED period gets its own automatic-closing deadline.
    """
    sla = _locked_sla(ticket)
    automation_settings = settings_for(ticket.organization)
    enabled = automation_settings.is_enabled and access.plan_includes(ticket.organization_id, "automation")
    now = timezone.now()
    status = ticket.status

    # From RESOLVED to CLOSED the ticket keeps the time it was resolved.
    sla.resolved_at = (sla.resolved_at or now) if status in FINISHED_STATUSES else None

    sla.customer_reminder_due_at = None
    if status == TicketStatus.WAITING_ON_CUSTOMER:
        sla.customer_reminder_sent_at = None
        if enabled and automation_settings.customer_reminders_enabled:
            waiting_time = timedelta(minutes=automation_settings.customer_waiting_reminder_minutes)
            sla.customer_reminder_due_at = now + waiting_time

    sla.auto_close_due_at = None
    if status == TicketStatus.RESOLVED and enabled and automation_settings.auto_close_enabled:
        sla.auto_close_due_at = now + timedelta(days=automation_settings.auto_close_resolved_after_days)

    if automatic and status == TicketStatus.CLOSED:
        sla.auto_closed_at = now
    sla.save()


def record_first_response(ticket):
    """A staff member's first public reply stops the first-response SLA (once)."""
    sla = _locked_sla(ticket)
    if sla.first_responded_at is None:
        sla.first_responded_at = timezone.now()
        sla.save(update_fields=["first_responded_at", "updated_at"])


def _locked_sla(ticket):
    # Tickets created before automation existed get their row on first use,
    # without SLA deadlines.
    return TicketSLA.objects.select_for_update().get_or_create(ticket=ticket)[0]
