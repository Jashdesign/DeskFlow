"""
Platform Admin operations: suspending and activating organisations, plans and
subscriptions. Each change is saved together with its audit log entry, in one
transaction. Business-rule violations raise django.core.exceptions.ValidationError
with messages keyed by field.

Subscriptions are administered by hand: DeskFlow takes no payments, so it never
decides on its own that a paid period has lapsed. Only trials and past-due grace
periods run out by themselves (see OrganizationSubscription.allows_changes).
"""

from dateutil.relativedelta import relativedelta
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.organizations.models import Organization

from .models import (
    AuditAction,
    AuditTarget,
    BillingCycle,
    OrganizationSubscription,
    Plan,
    PlatformAuditLog,
    SubscriptionStatus,
)

PLAN_FIELDS = (
    "name",
    "code",
    "description",
    "monthly_price",
    "annual_price",
    "currency",
    "max_staff_members",
    "max_monthly_tickets",
    "max_storage_bytes",
    "attachments_enabled",
    "automation_enabled",
    "sla_enabled",
    "is_active",
    "is_default",
)
SUBSCRIPTION_FIELDS = (
    "plan",
    "status",
    "billing_cycle",
    "starts_at",
    "current_period_start",
    "current_period_end",
    "trial_ends_at",
    "grace_period_ends_at",
    "cancel_at_period_end",
    "ended_at",
)
TARGET_TYPES = {
    Organization: AuditTarget.ORGANIZATION,
    Plan: AuditTarget.PLAN,
    OrganizationSubscription: AuditTarget.SUBSCRIPTION,
}
# Status changes made by editing a subscription. Cancelling and renewing are
# separate operations; a cancelled or expired subscription comes back by renewal.
STATUS_CHANGES = {
    SubscriptionStatus.TRIAL: {SubscriptionStatus.ACTIVE, SubscriptionStatus.EXPIRED},
    SubscriptionStatus.ACTIVE: {SubscriptionStatus.PAST_DUE, SubscriptionStatus.EXPIRED},
    SubscriptionStatus.PAST_DUE: {SubscriptionStatus.ACTIVE, SubscriptionStatus.EXPIRED},
    SubscriptionStatus.CANCELLED: set(),
    SubscriptionStatus.EXPIRED: set(),
}
CYCLE_LENGTHS = {BillingCycle.MONTHLY: relativedelta(months=1), BillingCycle.YEARLY: relativedelta(years=1)}

ALREADY_SUBSCRIBED = "This organization already has a subscription. Change that one instead."
PLAN_NOT_OFFERED = "This plan is inactive, so it can't be newly assigned."
DEFAULT_PLAN_INACTIVE = "Only an active plan can be the default plan."
DEFAULT_PLAN_PROTECTED = (
    "This is the default plan for new organizations. Make another plan the default, or clear the default, first."
)
PLAN_IN_USE = "This plan has subscriptions, so it can't be deleted. Deactivate it instead."
SUBSCRIPTION_ENDED = "This subscription has already ended. Renew it instead."


def record(*, actor, action, target, organization=None, previous=None, new=None):
    return PlatformAuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=TARGET_TYPES[type(target)],
        target_id=target.pk,
        organization=organization,
        previous_values=previous or {},
        new_values=new or {},
    )


def _snapshot(instance, fields):
    """Plain values for the audit log; a plan is recorded by its code."""
    values = {}
    for field in fields:
        value = getattr(instance, field)
        values[field] = value.code if isinstance(value, Plan) else value
    return values


def _changes(before, after):
    """The fields that changed, as (previous values, new values)."""
    changed = [field for field in after if before[field] != after[field]]
    return {field: before[field] for field in changed}, {field: after[field] for field in changed}


def set_organization_active(organization, is_active, actor):
    """
    Activate or suspend an organisation. Only is_active changes: tenant
    endpoints then answer 404 for it, while its users, memberships, tickets
    and files are all kept for reactivation. Returns (organization, changed);
    repeating the call changes and records nothing.
    """
    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(pk=organization.pk)
        if organization.is_active == is_active:
            return organization, False
        organization.is_active = is_active
        organization.save(update_fields=["is_active", "updated_at"])
        record(
            actor=actor,
            action=AuditAction.ORGANIZATION_ACTIVATED if is_active else AuditAction.ORGANIZATION_SUSPENDED,
            target=organization,
            organization=organization,
            previous={"is_active": not is_active},
            new={"is_active": is_active},
        )
    return organization, True


def _retry_once_on_conflict(operation):
    """
    Run ``operation`` in a transaction, and once more if it hit a unique
    constraint. Two Platform Admins choosing a default plan at the same moment
    can both find no other default; the retry sees the one that committed.
    """
    try:
        with transaction.atomic():
            return operation()
    except IntegrityError:
        with transaction.atomic():
            return operation()


def _take_default(plan):
    """Unset any other default plan, locking it first. Returns its code, or None."""
    previous = Plan.objects.select_for_update().filter(is_default=True).exclude(pk=plan.pk).first()
    if previous is None:
        return None
    previous.is_default = False
    previous.save(update_fields=["is_default", "updated_at"])
    return previous.code


def _validate_plan(plan, was_default=False):
    if was_default and not plan.is_active:
        raise ValidationError({"is_active": DEFAULT_PLAN_PROTECTED})
    if plan.is_default and not plan.is_active:
        raise ValidationError({"is_default": DEFAULT_PLAN_INACTIVE})
    if (plan.monthly_price is not None or plan.annual_price is not None) and not plan.currency:
        raise ValidationError({"currency": "Set the currency of the prices."})


def create_plan(actor, **fields):
    def create():
        plan = Plan(**fields)
        _validate_plan(plan)
        previous_default = _take_default(plan) if plan.is_default else None
        plan.save()
        record(actor=actor, action=AuditAction.PLAN_CREATED, target=plan, new=_snapshot(plan, PLAN_FIELDS))
        if plan.is_default:
            record(
                actor=actor,
                action=AuditAction.DEFAULT_PLAN_CHANGED,
                target=plan,
                previous={"default_plan": previous_default},
                new={"default_plan": plan.code},
            )
        return plan

    return _retry_once_on_conflict(create)


def update_plan(plan, changes, actor):
    """
    Change a plan's fields. Activation, deactivation and default changes are
    recorded as their own audit events; the default plan can't be deactivated.
    """

    def update():
        locked = Plan.objects.select_for_update().get(pk=plan.pk)
        before = _snapshot(locked, PLAN_FIELDS)
        for field, value in changes.items():
            setattr(locked, field, value)
        _validate_plan(locked, was_default=before["is_default"])
        previous_default = _take_default(locked) if locked.is_default and not before["is_default"] else None
        locked.save()

        previous, new = _changes(before, _snapshot(locked, PLAN_FIELDS))
        if "is_active" in new:
            record(
                actor=actor,
                action=AuditAction.PLAN_ACTIVATED if locked.is_active else AuditAction.PLAN_DEACTIVATED,
                target=locked,
                previous={"is_active": previous["is_active"]},
                new={"is_active": new["is_active"]},
            )
        if "is_default" in new:
            record(
                actor=actor,
                action=AuditAction.DEFAULT_PLAN_CHANGED,
                target=locked,
                previous={"default_plan": locked.code if not locked.is_default else previous_default},
                new={"default_plan": locked.code if locked.is_default else None},
            )
        other_fields = [field for field in new if field not in ("is_active", "is_default")]
        if other_fields:
            record(
                actor=actor,
                action=AuditAction.PLAN_UPDATED,
                target=locked,
                previous={field: previous[field] for field in other_fields},
                new={field: new[field] for field in other_fields},
            )
        return locked

    return _retry_once_on_conflict(update)


def delete_plan(plan, actor):
    """Delete a plan that no subscription uses. The audit entry keeps its last values."""
    with transaction.atomic():
        plan = Plan.objects.select_for_update().get(pk=plan.pk)
        if plan.is_default:
            raise ValidationError({"non_field_errors": DEFAULT_PLAN_PROTECTED})
        if plan.subscriptions.exists():
            raise ValidationError({"non_field_errors": PLAN_IN_USE})
        record(actor=actor, action=AuditAction.PLAN_DELETED, target=plan, previous=_snapshot(plan, PLAN_FIELDS))
        plan.delete()


def _lock_offered_plan(plan):
    """
    Lock the plan's row (FOR NO KEY UPDATE) so it can't be deactivated or
    deleted before this assignment commits, and refuse inactive plans.
    """
    plan = Plan.objects.select_for_update(no_key=True).filter(pk=plan.pk, is_active=True).first()
    if plan is None:
        raise ValidationError({"plan": PLAN_NOT_OFFERED})
    return plan


def _lock_subscription(subscription):
    return (
        OrganizationSubscription.objects.select_for_update(of=("self",))
        .select_related("organization", "plan")
        .get(pk=subscription.pk)
    )


def add_cycle(start, billing_cycle):
    return start + CYCLE_LENGTHS[billing_cycle]


def _validate_subscription(subscription):
    errors = {}
    if subscription.status == SubscriptionStatus.TRIAL and (
        subscription.trial_ends_at is None or subscription.trial_ends_at <= subscription.starts_at
    ):
        errors["trial_ends_at"] = "A trial needs an end date after the subscription starts."
    if subscription.status == SubscriptionStatus.PAST_DUE and subscription.grace_period_ends_at is None:
        errors["grace_period_ends_at"] = "A past-due subscription needs the end of its grace period."
    start, end = subscription.current_period_start, subscription.current_period_end
    if end is not None and start is None:
        errors["current_period_start"] = "Set when the billing period starts."
    elif start is not None and end is not None and end <= start:
        errors["current_period_end"] = "The billing period must end after it starts."
    elif (
        subscription.billing_cycle != BillingCycle.NONE
        and subscription.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)
        and (start is None or end is None)
    ):
        errors["current_period_end"] = "Monthly and yearly subscriptions need a current billing period."
    if errors:
        raise ValidationError(errors)


def assign_subscription(*, actor, organization, plan, status, billing_cycle, **dates):
    """
    Give an organisation its subscription (TRIAL or ACTIVE). A monthly or
    yearly ACTIVE subscription without dates gets one billing period from its
    start. The organisation's row is locked, so two assignments can't both
    pass the one-subscription check; the unique constraint backs it up.
    """
    now = timezone.now()
    subscription = OrganizationSubscription(
        organization=organization,
        status=status,
        billing_cycle=billing_cycle,
        starts_at=dates.get("starts_at") or now,
        current_period_start=dates.get("current_period_start"),
        current_period_end=dates.get("current_period_end"),
        trial_ends_at=dates.get("trial_ends_at"),
    )
    if (
        status == SubscriptionStatus.ACTIVE
        and billing_cycle != BillingCycle.NONE
        and subscription.current_period_start is None
        and subscription.current_period_end is None
    ):
        subscription.current_period_start = subscription.starts_at
        subscription.current_period_end = add_cycle(subscription.starts_at, billing_cycle)
    try:
        with transaction.atomic():
            Organization.objects.select_for_update().get(pk=organization.pk)
            if OrganizationSubscription.objects.filter(organization=organization).exists():
                raise ValidationError({"organization": ALREADY_SUBSCRIBED})
            subscription.plan = _lock_offered_plan(plan)
            _validate_subscription(subscription)
            subscription.save()
            record(
                actor=actor,
                action=AuditAction.SUBSCRIPTION_ASSIGNED,
                target=subscription,
                organization=organization,
                new=_snapshot(subscription, SUBSCRIPTION_FIELDS),
            )
    except IntegrityError:
        raise ValidationError({"organization": ALREADY_SUBSCRIBED}) from None
    return subscription


def create_default_subscription(organization):
    """
    Give a newly registered organisation the default plan, if one is set:
    ACTIVE, not billed, with no end date. Runs inside the registration's
    transaction, so if it fails the registration is undone too. Database
    constraints guarantee at most one default plan, and that it is active.
    """
    default_plans = Plan.objects.select_for_update(no_key=True).filter(is_default=True)
    # A locking read skips a default plan that is being replaced at this very
    # moment; reading again then finds the new default.
    plan = default_plans.first() or default_plans.first()
    if plan is None:
        return None
    now = timezone.now()
    subscription = OrganizationSubscription.objects.create(
        organization=organization,
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        billing_cycle=BillingCycle.NONE,
        starts_at=now,
        current_period_start=now,
    )
    record(
        actor=None,
        action=AuditAction.SUBSCRIPTION_ASSIGNED,
        target=subscription,
        organization=organization,
        new=_snapshot(subscription, SUBSCRIPTION_FIELDS),
    )
    return subscription


def _save_change(subscription, before, actor, action):
    _validate_subscription(subscription)
    subscription.save()
    previous, new = _changes(before, _snapshot(subscription, SUBSCRIPTION_FIELDS))
    record(
        actor=actor,
        action=action,
        target=subscription,
        organization=subscription.organization,
        previous=previous,
        new=new,
    )
    return subscription


def update_subscription(subscription, changes, actor):
    """
    Change the plan, billing cycle, dates or status. Status changes follow
    STATUS_CHANGES: PAST_DUE needs a grace period that ends in the future,
    EXPIRED ends access now, and leaving PAST_DUE clears the grace period.
    """
    with transaction.atomic():
        subscription = _lock_subscription(subscription)
        before = _snapshot(subscription, SUBSCRIPTION_FIELDS)
        now = timezone.now()
        status = changes.get("status", subscription.status)

        if status != subscription.status and status not in STATUS_CHANGES[subscription.status]:
            raise ValidationError(
                {
                    "status": f"A {subscription.get_status_display().lower()} subscription can't be changed to "
                    f"{SubscriptionStatus(status).label.lower()} here. Use cancel or renew."
                }
            )
        trial_end = changes.get("trial_ends_at", subscription.trial_ends_at)
        if trial_end != subscription.trial_ends_at and status != SubscriptionStatus.TRIAL:
            raise ValidationError({"trial_ends_at": "Only trials have a trial end date."})
        grace_end = changes.get("grace_period_ends_at", subscription.grace_period_ends_at)
        if grace_end is not None and grace_end != subscription.grace_period_ends_at:
            if status != SubscriptionStatus.PAST_DUE:
                raise ValidationError({"grace_period_ends_at": "Only past-due subscriptions have a grace period."})
            if grace_end <= now:
                raise ValidationError({"grace_period_ends_at": "The grace period must end in the future."})
        if "plan" in changes and changes["plan"].pk != subscription.plan_id:
            changes["plan"] = _lock_offered_plan(changes["plan"])

        for field, value in changes.items():
            setattr(subscription, field, value)
        if status != before["status"]:
            if status == SubscriptionStatus.PAST_DUE and subscription.grace_period_ends_at is None:
                raise ValidationError({"grace_period_ends_at": "Set when the grace period ends."})
            if before["status"] == SubscriptionStatus.PAST_DUE:
                subscription.grace_period_ends_at = None
            if status == SubscriptionStatus.EXPIRED:
                subscription.ended_at = now
        if not _changes(before, _snapshot(subscription, SUBSCRIPTION_FIELDS))[1]:
            return subscription
        return _save_change(subscription, before, actor, AuditAction.SUBSCRIPTION_UPDATED)


def cancel_subscription(subscription, *, at_period_end, actor):
    """
    Cancel now (access ends immediately) or at the end of the current billing
    period (access continues until then).
    """
    with transaction.atomic():
        subscription = _lock_subscription(subscription)
        before = _snapshot(subscription, SUBSCRIPTION_FIELDS)
        now = timezone.now()
        if not subscription.allows_changes(now):
            raise ValidationError({"non_field_errors": SUBSCRIPTION_ENDED})
        if at_period_end:
            if subscription.status == SubscriptionStatus.CANCELLED:
                raise ValidationError({"at_period_end": "This subscription is already set to end with its period."})
            if subscription.current_period_end is None or subscription.current_period_end <= now:
                raise ValidationError(
                    {"at_period_end": "No billing period is running, so it can only be cancelled immediately."}
                )
            subscription.ended_at = subscription.current_period_end
        else:
            subscription.ended_at = now
        subscription.status = SubscriptionStatus.CANCELLED
        subscription.cancel_at_period_end = at_period_end
        return _save_change(subscription, before, actor, AuditAction.SUBSCRIPTION_CANCELLED)


def renew_subscription(subscription, actor):
    """
    Start the next billing period: a trial becomes ACTIVE, a cancellation set
    for the period's end is undone, and a subscription whose access ended comes
    back (its plan must still be active). While the current period is still
    running, its end moves one billing cycle later and its start stays, so
    today stays inside the current period and no time is lost or doubled.
    A subscription without a billing cycle becomes ACTIVE with no end date.
    """
    with transaction.atomic():
        subscription = _lock_subscription(subscription)
        before = _snapshot(subscription, SUBSCRIPTION_FIELDS)
        now = timezone.now()
        running = subscription.allows_changes(now)
        if not running:
            _lock_offered_plan(subscription.plan)

        if subscription.billing_cycle == BillingCycle.NONE:
            if subscription.status == SubscriptionStatus.ACTIVE:
                raise ValidationError(
                    {"billing_cycle": "This subscription isn't billed and has no end date, so there is nothing to renew."}
                )
            subscription.current_period_start, subscription.current_period_end = now, None
        else:
            period_end = subscription.current_period_end
            if running and subscription.status != SubscriptionStatus.TRIAL and period_end and period_end > now:
                subscription.current_period_end = add_cycle(period_end, subscription.billing_cycle)
            else:
                subscription.current_period_start = now
                subscription.current_period_end = add_cycle(now, subscription.billing_cycle)
        subscription.status = SubscriptionStatus.ACTIVE
        subscription.cancel_at_period_end = False
        subscription.grace_period_ends_at = None
        subscription.ended_at = None
        return _save_change(subscription, before, actor, AuditAction.SUBSCRIPTION_RENEWED)
