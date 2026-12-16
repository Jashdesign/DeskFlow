from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.organizations.models import Membership, Organization
from apps.tickets.models import Category, Ticket

# Allowed ranges for the configurable intervals.
FIRST_RESPONSE_MINUTES = (15, 30 * 24 * 60)
RESOLUTION_MINUTES = (15, 90 * 24 * 60)
REMINDER_MINUTES = (60, 30 * 24 * 60)
AUTO_CLOSE_DAYS = (1, 90)


def _range(field, limits):
    low, high = limits
    return models.Q(**{f"{field}__gte": low, f"{field}__lte": high})


def _limits(limits):
    low, high = limits
    return [MinValueValidator(low), MaxValueValidator(high)]


class OrganizationAutomationSettings(models.Model):
    """
    An organisation's automation switches and timings, one row per
    organisation (created with the defaults when first needed). Timings are
    calendar time in UTC: there are no business hours or holidays.
    """

    organization = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="automation_settings"
    )
    is_enabled = models.BooleanField(default=True, help_text="Master switch for every automation below.")
    category_auto_assignment_enabled = models.BooleanField(default=True)
    sla_enabled = models.BooleanField(default=True)
    first_response_sla_minutes = models.PositiveIntegerField(
        default=24 * 60, validators=_limits(FIRST_RESPONSE_MINUTES)
    )
    resolution_sla_minutes = models.PositiveIntegerField(default=5 * 24 * 60, validators=_limits(RESOLUTION_MINUTES))
    sla_escalation_enabled = models.BooleanField(default=True)
    customer_reminders_enabled = models.BooleanField(default=True)
    customer_waiting_reminder_minutes = models.PositiveIntegerField(
        default=2 * 24 * 60, validators=_limits(REMINDER_MINUTES)
    )
    # Off by default: closing tickets is never something an organisation
    # should discover after the fact.
    auto_close_enabled = models.BooleanField(default=False)
    auto_close_resolved_after_days = models.PositiveIntegerField(default=7, validators=_limits(AUTO_CLOSE_DAYS))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "organization automation settings"
        constraints = [
            models.CheckConstraint(
                condition=_range("first_response_sla_minutes", FIRST_RESPONSE_MINUTES),
                name="automation_first_response_minutes_range",
            ),
            models.CheckConstraint(
                condition=_range("resolution_sla_minutes", RESOLUTION_MINUTES),
                name="automation_resolution_minutes_range",
            ),
            models.CheckConstraint(
                condition=_range("customer_waiting_reminder_minutes", REMINDER_MINUTES),
                name="automation_reminder_minutes_range",
            ),
            models.CheckConstraint(
                condition=_range("auto_close_resolved_after_days", AUTO_CLOSE_DAYS),
                name="automation_auto_close_days_range",
            ),
        ]

    def __str__(self):
        return f"Automation settings of {self.organization}"


class CategoryAssignmentRule(models.Model):
    """
    New tickets in ``category`` are assigned to ``assignee``. The service
    checks at assignment time that the assignee is still an active employee,
    so a deactivated assignee is simply skipped.
    """

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="category_assignment_rules"
    )
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="assignment_rules")
    assignee = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="category_assignment_rules")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "category"],
                condition=models.Q(is_active=True),
                name="unique_active_assignment_rule_per_category",
            ),
        ]

    def __str__(self):
        return f"{self.category} -> {self.assignee}"


class TicketSLA(models.Model):
    """
    A ticket's SLA deadlines and the automation timers that depend on its
    status. Each deadline is fixed when its period starts, from the settings
    at that moment, so a later settings change applies to new periods only.
    Rows are only changed while the ticket's row is locked.
    """

    ticket = models.OneToOneField(Ticket, on_delete=models.CASCADE, related_name="sla")
    # Empty when SLAs were off as the ticket was created.
    first_response_due_at = models.DateTimeField(null=True, blank=True)
    resolution_due_at = models.DateTimeField(null=True, blank=True)
    first_responded_at = models.DateTimeField(null=True, blank=True)
    # When the ticket was last resolved or closed; cleared when it is reopened.
    resolved_at = models.DateTimeField(null=True, blank=True)
    first_response_breached_at = models.DateTimeField(null=True, blank=True)
    resolution_breached_at = models.DateTimeField(null=True, blank=True)
    # Set when the ticket starts waiting on the customer; cleared when it stops.
    customer_reminder_due_at = models.DateTimeField(null=True, blank=True)
    customer_reminder_sent_at = models.DateTimeField(null=True, blank=True)
    # Set when the ticket is resolved with automatic closing on; cleared when it leaves RESOLVED.
    auto_close_due_at = models.DateTimeField(null=True, blank=True)
    auto_closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ticket SLA"
        # Partial indexes for the scheduler's queries: each covers only the
        # rows that still have something due.
        indexes = [
            models.Index(
                fields=["first_response_due_at"],
                condition=models.Q(
                    first_response_due_at__isnull=False,
                    first_responded_at__isnull=True,
                    first_response_breached_at__isnull=True,
                ),
                name="sla_first_response_due_idx",
            ),
            models.Index(
                fields=["resolution_due_at"],
                condition=models.Q(
                    resolution_due_at__isnull=False,
                    resolved_at__isnull=True,
                    resolution_breached_at__isnull=True,
                ),
                name="sla_resolution_due_idx",
            ),
            models.Index(
                fields=["customer_reminder_due_at"],
                condition=models.Q(customer_reminder_due_at__isnull=False, customer_reminder_sent_at__isnull=True),
                name="sla_customer_reminder_due_idx",
            ),
            models.Index(
                fields=["auto_close_due_at"],
                condition=models.Q(auto_close_due_at__isnull=False),
                name="sla_auto_close_due_idx",
            ),
        ]

    def __str__(self):
        return f"SLA of ticket {self.ticket_id}"
