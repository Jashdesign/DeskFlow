"""
DeskFlow's SaaS layer: plans, each organisation's subscription to one, and the
platform audit log. Only Platform Admins (superusers) change these, through
/api/v1/platform/; Company Admins can read their own plan and usage.

V1 takes no payments: prices are informational and subscriptions are
administered by hand.
"""

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Case, F, OuterRef, Q, Subquery, When
from django.db.models.fields.json import KT
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.organizations.models import Organization

CURRENCY_CODE = RegexValidator(r"^[A-Z]{3}$", "Use a three-letter currency code in capitals, such as USD or EUR.")
UNLIMITED_HELP = "Empty means unlimited; 0 means none at all."


class Plan(models.Model):
    """
    What an organisation on this plan may use. Changing a plan applies to every
    organisation on it at once; data above a lowered limit is kept, but nothing
    new is accepted until usage is back under the limit.
    """

    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=50, unique=True, help_text="Stable identifier, e.g. `starter`.")
    description = models.TextField(blank=True)
    monthly_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Empty when the plan isn't sold monthly.",
    )
    annual_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Empty when the plan isn't sold yearly.",
    )
    currency = models.CharField(
        max_length=3, blank=True, validators=[CURRENCY_CODE], help_text="Required when a price is set."
    )
    # At least 1 when set: every organisation keeps the Company Admin who registered it.
    max_staff_members = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Active Company Admins and Support Agents. Empty means unlimited.",
    )
    max_monthly_tickets = models.PositiveIntegerField(
        null=True, blank=True, help_text="New tickets per calendar month (UTC). " + UNLIMITED_HELP
    )
    max_storage_bytes = models.PositiveBigIntegerField(
        null=True, blank=True, help_text="Total size of ticket attachments. " + UNLIMITED_HELP
    )
    attachments_enabled = models.BooleanField(default=True)
    automation_enabled = models.BooleanField(
        default=True, help_text="Category assignment, customer reminders and automatic closing."
    )
    sla_enabled = models.BooleanField(default=True, help_text="SLA deadlines and breach escalation.")
    is_active = models.BooleanField(default=True, help_text="Only active plans can be newly assigned.")
    is_default = models.BooleanField(default=False, help_text="Given to newly registered organizations.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(monthly_price__isnull=True) | Q(monthly_price__gte=0),
                name="plan_monthly_price_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(annual_price__isnull=True) | Q(annual_price__gte=0),
                name="plan_annual_price_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(currency="") | Q(currency__regex=r"^[A-Z]{3}$"), name="plan_currency_code_valid"
            ),
            models.CheckConstraint(
                condition=Q(monthly_price__isnull=True, annual_price__isnull=True) | ~Q(currency=""),
                name="plan_price_has_currency",
            ),
            models.CheckConstraint(
                condition=Q(max_staff_members__isnull=True) | Q(max_staff_members__gte=1),
                name="plan_staff_limit_at_least_one",
            ),
            models.CheckConstraint(condition=Q(is_default=False) | Q(is_active=True), name="plan_default_is_active"),
            # At most one default plan, so registration never has to choose.
            models.UniqueConstraint(fields=["is_default"], condition=Q(is_default=True), name="unique_default_plan"),
        ]

    def __str__(self):
        return self.name


class SubscriptionStatus(models.TextChoices):
    TRIAL = "TRIAL", "Trial"
    ACTIVE = "ACTIVE", "Active"
    PAST_DUE = "PAST_DUE", "Past due"
    CANCELLED = "CANCELLED", "Cancelled"
    EXPIRED = "EXPIRED", "Expired"


class BillingCycle(models.TextChoices):
    MONTHLY = "MONTHLY", "Monthly"
    YEARLY = "YEARLY", "Yearly"
    NONE = "NONE", "Not billed"


class SubscriptionQuerySet(models.QuerySet):
    def allowing_changes(self, now):
        """The subscriptions OrganizationSubscription.allows_changes() accepts at ``now``. Keep the two in step."""
        return self.filter(
            Q(status=SubscriptionStatus.ACTIVE)
            | Q(status=SubscriptionStatus.TRIAL, trial_ends_at__gt=now)
            | Q(status=SubscriptionStatus.PAST_DUE, grace_period_ends_at__gt=now)
            | Q(status=SubscriptionStatus.CANCELLED, cancel_at_period_end=True, current_period_end__gt=now)
        )

    def expire_lapsed(self):
        """
        Store EXPIRED on trials and past-due subscriptions whose time has run
        out. Access never waits for this, because allows_changes() reads the
        dates; it keeps the stored status right for lists, filters and counts.
        """
        now = timezone.now()
        trials = self.filter(status=SubscriptionStatus.TRIAL, trial_ends_at__lte=now).update(
            status=SubscriptionStatus.EXPIRED, ended_at=F("trial_ends_at"), updated_at=now
        )
        past_due = self.filter(status=SubscriptionStatus.PAST_DUE, grace_period_ends_at__lte=now).update(
            status=SubscriptionStatus.EXPIRED, ended_at=F("grace_period_ends_at"), updated_at=now
        )
        return trials + past_due


class OrganizationSubscription(models.Model):
    """
    An organisation's plan and where its subscription stands; at most one per
    organisation. Organisations without one (such as those registered before
    plans existed) have no limits. All times are UTC.
    """

    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="subscription")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=20, choices=SubscriptionStatus.choices)
    billing_cycle = models.CharField(max_length=20, choices=BillingCycle.choices, default=BillingCycle.NONE)
    starts_at = models.DateTimeField()
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    trial_ends_at = models.DateTimeField(null=True, blank=True, help_text="Required for TRIAL.")
    grace_period_ends_at = models.DateTimeField(
        null=True, blank=True, help_text="Required for PAST_DUE: access continues until then."
    )
    cancel_at_period_end = models.BooleanField(
        default=False, help_text="A CANCELLED subscription that keeps access until current_period_end."
    )
    ended_at = models.DateTimeField(null=True, blank=True, help_text="When access ended or will end.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SubscriptionQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=SubscriptionStatus.values), name="subscription_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(billing_cycle__in=BillingCycle.values), name="subscription_billing_cycle_valid"
            ),
            models.CheckConstraint(
                condition=~Q(status=SubscriptionStatus.TRIAL) | Q(trial_ends_at__isnull=False),
                name="subscription_trial_has_end",
            ),
            models.CheckConstraint(
                condition=~Q(status=SubscriptionStatus.PAST_DUE) | Q(grace_period_ends_at__isnull=False),
                name="subscription_past_due_has_grace_period",
            ),
            models.CheckConstraint(
                condition=Q(cancel_at_period_end=False)
                | Q(status=SubscriptionStatus.CANCELLED, current_period_end__isnull=False),
                name="subscription_cancel_at_period_end_valid",
            ),
            models.CheckConstraint(
                condition=Q(current_period_start__isnull=True)
                | Q(current_period_end__isnull=True)
                | Q(current_period_end__gt=F("current_period_start")),
                name="subscription_period_ends_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.organization} - {self.plan} ({self.get_status_display()})"

    def allows_changes(self, now=None):
        """
        The central access rule. While it holds, the organisation works within
        its plan's limits; afterwards its data is read-only: no new tickets,
        replies, uploads or staff. Twin of SubscriptionQuerySet.allowing_changes().
        """
        now = now or timezone.now()
        if self.status == SubscriptionStatus.ACTIVE:
            return True
        if self.status == SubscriptionStatus.TRIAL:
            return self.trial_ends_at > now
        if self.status == SubscriptionStatus.PAST_DUE:
            return self.grace_period_ends_at > now
        if self.status == SubscriptionStatus.CANCELLED:
            return self.cancel_at_period_end and self.current_period_end > now
        return False


class AuditAction(models.TextChoices):
    ORGANIZATION_ACTIVATED = "ORGANIZATION_ACTIVATED", "Organization activated"
    ORGANIZATION_SUSPENDED = "ORGANIZATION_SUSPENDED", "Organization suspended"
    PLAN_CREATED = "PLAN_CREATED", "Plan created"
    PLAN_UPDATED = "PLAN_UPDATED", "Plan updated"
    PLAN_ACTIVATED = "PLAN_ACTIVATED", "Plan activated"
    PLAN_DEACTIVATED = "PLAN_DEACTIVATED", "Plan deactivated"
    PLAN_DELETED = "PLAN_DELETED", "Plan deleted"
    DEFAULT_PLAN_CHANGED = "DEFAULT_PLAN_CHANGED", "Default plan changed"
    SUBSCRIPTION_ASSIGNED = "SUBSCRIPTION_ASSIGNED", "Subscription assigned"
    SUBSCRIPTION_UPDATED = "SUBSCRIPTION_UPDATED", "Subscription changed"
    SUBSCRIPTION_CANCELLED = "SUBSCRIPTION_CANCELLED", "Subscription cancelled"
    SUBSCRIPTION_RENEWED = "SUBSCRIPTION_RENEWED", "Subscription renewed"


class AuditTarget(models.TextChoices):
    ORGANIZATION = "ORGANIZATION", "Organization"
    PLAN = "PLAN", "Plan"
    SUBSCRIPTION = "SUBSCRIPTION", "Subscription"


class PlatformAuditLogQuerySet(models.QuerySet):
    def with_target_name(self):
        """
        Adds ``target_name`` to plan entries: the plan's current name or, once
        the plan is deleted, the name its deletion entry recorded.
        """
        plan_name = Plan.objects.filter(pk=OuterRef("target_id")).values("name")[:1]
        deleted_plan_name = self.model.objects.filter(
            action=AuditAction.PLAN_DELETED, target_id=OuterRef("target_id")
        ).values(name=KT("previous_values__name"))[:1]
        return self.annotate(
            target_name=Case(
                When(target_type=AuditTarget.PLAN, then=Coalesce(Subquery(plan_name), Subquery(deleted_plan_name))),
                default=None,
                output_field=models.CharField(),
            )
        )


class PlatformAuditLog(models.Model):
    """
    Append-only record of platform-level changes, written in the same
    transaction as the change. Values are JSON snapshots of plain fields
    (never credentials or tokens), so entries stay readable after the records
    change or are deleted. ``actor`` is empty for changes DeskFlow made itself,
    such as the default subscription given at registration.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="platform_audit_logs",
    )
    action = models.CharField(max_length=40, choices=AuditAction.choices)
    target_type = models.CharField(max_length=20, choices=AuditTarget.choices)
    target_id = models.PositiveBigIntegerField()
    organization = models.ForeignKey(
        Organization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="platform_audit_logs",
    )
    previous_values = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    new_values = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PlatformAuditLogQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["created_at"], name="platform_audit_created_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(action__in=AuditAction.values), name="platform_audit_action_valid"),
            models.CheckConstraint(
                condition=Q(target_type__in=AuditTarget.values), name="platform_audit_target_type_valid"
            ),
        ]

    def __str__(self):
        return f"{self.get_action_display()} ({self.target_type} {self.target_id})"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Platform audit log entries can't be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Platform audit log entries can't be deleted.")
