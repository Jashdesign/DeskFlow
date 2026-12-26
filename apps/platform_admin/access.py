"""
Plan limits and subscription access for tenant operations: the one place that
decides whether an organisation may add staff, open tickets, upload files and
run automation. Organisations without a subscription have no limits.

Access policy (OrganizationSubscription.allows_changes): TRIAL until
trial_ends_at, ACTIVE, PAST_DUE until grace_period_ends_at, and CANCELLED with
cancel_at_period_end until current_period_end. Otherwise the organisation is
read-only: its data can still be read, but nothing new is accepted. For each
plan limit, NULL means unlimited and 0 means none.

The ensure_* functions lock the organisation's row before counting, so
simultaneous requests take turns and together can't exceed a limit. Call them
inside the transaction that then creates the records.
"""

from datetime import timezone as dt_timezone

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.organizations.models import EMPLOYEE_ROLES, Invitation, InvitationStatus, Membership, Organization
from apps.tickets.models import Ticket, TicketAttachment

from .models import OrganizationSubscription

READ_ONLY = "This organization's DeskFlow subscription has ended, so it is read-only until the subscription is renewed."
ATTACHMENTS_NOT_INCLUDED = "This organization's plan doesn't include file attachments. Send it without files."
STORAGE_LIMIT_REACHED = (
    "These files would take this organization over its plan's file storage limit. Send it without files."
)


class PlanRestricted(PermissionDenied):
    """The subscription's state or a plan limit refuses the operation (403)."""

    default_code = "plan_restricted"


def _staff_members(count):
    return f"{count} active staff member{'' if count == 1 else 's'}"


def current_subscription(organization_id):
    """The organisation's subscription with its plan, or None."""
    return OrganizationSubscription.objects.select_related("plan").filter(organization_id=organization_id).first()


def allows_changes(organization_id):
    subscription = current_subscription(organization_id)
    return subscription is None or subscription.allows_changes()


def plan_includes(organization_id, feature):
    """Whether the organisation may use ``feature`` ("attachments", "automation" or "sla") now."""
    subscription = current_subscription(organization_id)
    if subscription is None:
        return True
    return subscription.allows_changes() and getattr(subscription.plan, f"{feature}_enabled")


def plan_includes_q(feature, now, prefix=""):
    """
    plan_includes() as a filter, for queries over many organisations.
    ``prefix`` leads from the queried model to the organisation, for example
    "ticket__organization__".
    """
    allowed = OrganizationSubscription.objects.allowing_changes(now).filter(**{f"plan__{feature}_enabled": True})
    return Q(**{f"{prefix}subscription__isnull": True}) | Q(**{f"{prefix}subscription__in": allowed})


def month_start(now=None):
    """Start of the current calendar month in UTC, when monthly ticket limits reset."""
    now = (now or timezone.now()).astimezone(dt_timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def active_staff(organization_id):
    """Active Company Admin and Support Agent memberships: what the staff limit counts."""
    return Membership.objects.filter(organization_id=organization_id, role__in=EMPLOYEE_ROLES, is_active=True)


def pending_invitations(organization_id):
    return Invitation.objects.filter(
        organization_id=organization_id, status=InvitationStatus.PENDING, expires_at__gt=timezone.now()
    )


def tickets_this_month(organization_id):
    return Ticket.objects.filter(organization_id=organization_id, created_at__gte=month_start())


def storage_used(organization_id):
    """Bytes of every attachment stored for the organisation's tickets."""
    attachments = TicketAttachment.objects.filter(ticket__organization_id=organization_id)
    return attachments.aggregate(total=Sum("size"))["total"] or 0


def usage(organization_id):
    """The organisation's current usage next to its plan's limits."""
    subscription = current_subscription(organization_id)
    plan = subscription.plan if subscription else None
    return {
        "has_subscription": subscription is not None,
        "allows_changes": subscription is None or subscription.allows_changes(),
        "month_start": month_start(),
        "staff_members": {
            "used": active_staff(organization_id).count(),
            "pending_invitations": pending_invitations(organization_id).count(),
            "limit": plan.max_staff_members if plan else None,
        },
        "monthly_tickets": {
            "used": tickets_this_month(organization_id).count(),
            "limit": plan.max_monthly_tickets if plan else None,
        },
        "storage_bytes": {
            "used": storage_used(organization_id),
            "limit": plan.max_storage_bytes if plan else None,
        },
        "features": {
            "attachments": plan.attachments_enabled if plan else True,
            "automation": plan.automation_enabled if plan else True,
            "sla": plan.sla_enabled if plan else True,
        },
    }


def _locked_subscription(organization_id):
    """
    Lock the organisation's row, then read its subscription. Refuses
    organisations whose subscription no longer allows changes.
    """
    Organization.objects.select_for_update().get(pk=organization_id)
    subscription = current_subscription(organization_id)
    if subscription is not None and not subscription.allows_changes():
        raise PlanRestricted(READ_ONLY)
    return subscription


def ensure_can_invite_staff(organization_id, excluding=None):
    """
    Room for one more employee on top of the active staff and the pending
    invitations (``excluding`` one being resent): a new invitation or a
    reactivation. Pending invitations count towards the staff limit, so
    accepting all of them can't go over it.
    """
    subscription = _locked_subscription(organization_id)
    limit = subscription.plan.max_staff_members if subscription else None
    if limit is None:
        return
    pending = pending_invitations(organization_id)
    if excluding is not None:
        pending = pending.exclude(pk=excluding.pk)
    if active_staff(organization_id).count() + pending.count() >= limit:
        raise PlanRestricted(
            f"Your plan allows {_staff_members(limit)}, counting pending invitations. "
            "Deactivate an employee or revoke an invitation first."
        )


def ensure_can_add_staff(organization_id):
    """Room for one more active employee when an invitation, already counted while pending, is accepted."""
    subscription = _locked_subscription(organization_id)
    limit = subscription.plan.max_staff_members if subscription else None
    if limit is not None and active_staff(organization_id).count() >= limit:
        raise PlanRestricted(f"This organization's plan allows {_staff_members(limit)}, and all of them are in use.")


def ensure_can_create_ticket(organization_id):
    subscription = _locked_subscription(organization_id)
    limit = subscription.plan.max_monthly_tickets if subscription else None
    if limit is not None and tickets_this_month(organization_id).count() >= limit:
        raise PlanRestricted(
            "This organization can't accept new tickets this month: it has reached its plan's monthly ticket limit."
        )


def ensure_can_store_attachments(organization_id, files):
    subscription = _locked_subscription(organization_id)
    if subscription is None:
        return
    if not subscription.plan.attachments_enabled:
        raise PlanRestricted(ATTACHMENTS_NOT_INCLUDED)
    limit = subscription.plan.max_storage_bytes
    if limit is not None and storage_used(organization_id) + sum(file.size for file in files) > limit:
        raise PlanRestricted(STORAGE_LIMIT_REACHED)
