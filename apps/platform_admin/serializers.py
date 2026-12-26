from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from apps.organizations.models import Membership, MembershipRole, Organization

from .models import (
    CURRENCY_CODE,
    AuditAction,
    BillingCycle,
    OrganizationSubscription,
    Plan,
    PlatformAuditLog,
    SubscriptionStatus,
)

User = get_user_model()

PLAN_CODE_TAKEN = "A plan with this code already exists."


class PlanSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = ("id", "name", "code", "is_active")
        read_only_fields = fields


class PlatformOrganizationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ("id", "name", "slug", "is_active")
        read_only_fields = fields


class ActorSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name")
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor = ActorSerializer(read_only=True, allow_null=True)
    organization = PlatformOrganizationSummarySerializer(read_only=True, allow_null=True)
    target_name = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="For plan entries, the plan's current name, or the name it had when it was deleted; null otherwise.",
    )

    class Meta:
        model = PlatformAuditLog
        fields = (
            "id",
            "action",
            "target_type",
            "target_id",
            "target_name",
            "actor",
            "organization",
            "previous_values",
            "new_values",
            "created_at",
        )
        read_only_fields = fields


class AuditLogFilterSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=AuditAction.choices, required=False)
    organization = serializers.IntegerField(required=False, min_value=1, help_text="Organization ID.")
    actor = serializers.IntegerField(required=False, min_value=1, help_text="User ID of the Platform Admin.")
    created_after = serializers.DateTimeField(required=False, help_text="Entries at or after this time.")
    created_before = serializers.DateTimeField(required=False, help_text="Entries before this time.")

    def validate(self, attrs):
        after, before = attrs.get("created_after"), attrs.get("created_before")
        if after and before and before <= after:
            raise serializers.ValidationError({"created_before": "The end date must be after the start date."})
        return attrs

    def filters(self):
        lookups = {
            "action": "action",
            "organization": "organization_id",
            "actor": "actor_id",
            "created_after": "created_at__gte",
            "created_before": "created_at__lt",
        }
        return {lookups[name]: value for name, value in self.validated_data.items()}


class PlanSerializer(serializers.ModelSerializer):
    code = serializers.SlugField(
        max_length=50,
        validators=[UniqueValidator(queryset=Plan.objects.all(), message=PLAN_CODE_TAKEN, lookup="iexact")],
        help_text="Stable identifier in lowercase, e.g. `starter`. Can't be changed later.",
    )
    currency = serializers.CharField(
        max_length=3, required=False, allow_blank=True, help_text="Three-letter code such as USD; required with a price."
    )
    subscription_count = serializers.IntegerField(read_only=True, help_text="Organizations on this plan.")

    class Meta:
        model = Plan
        fields = (
            "id",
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
            "subscription_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "subscription_count", "created_at", "updated_at")
        # Making a plan the default unsets the previous default (services.py),
        # so the one-default constraint must not refuse it here.
        extra_kwargs = {"is_default": {"validators": []}}

    def validate_code(self, value):
        return value.lower()

    def validate_currency(self, value):
        value = value.upper()
        if value and not CURRENCY_CODE.regex.fullmatch(value):
            raise serializers.ValidationError(CURRENCY_CODE.message)
        return value


class PlanUpdateSerializer(PlanSerializer):
    code = serializers.SlugField(read_only=True)


class OrganizationListSerializer(serializers.ModelSerializer):
    plan = PlanSummarySerializer(source="subscription.plan", read_only=True, allow_null=True)
    subscription_status = serializers.ChoiceField(
        source="subscription.status", choices=SubscriptionStatus.choices, read_only=True, allow_null=True
    )
    active_staff_count = serializers.IntegerField(read_only=True)
    customer_count = serializers.IntegerField(read_only=True)
    ticket_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "email",
            "is_active",
            "created_at",
            "active_staff_count",
            "customer_count",
            "ticket_count",
            "plan",
            "subscription_status",
        )
        read_only_fields = fields


class OrganizationFilterSerializer(serializers.Serializer):
    is_active = serializers.BooleanField(
        required=False, help_text="`true` for active organizations, `false` for suspended ones."
    )
    plan = serializers.IntegerField(required=False, min_value=1, help_text="Plan ID of the subscription.")
    subscription_status = serializers.ChoiceField(
        choices=[*SubscriptionStatus.choices, ("NONE", "No subscription")],
        required=False,
        help_text="`NONE` lists organizations without a subscription.",
    )

    def filters(self):
        data = self.validated_data
        filters = {}
        if "is_active" in data:
            filters["is_active"] = data["is_active"]
        if "plan" in data:
            filters["subscription__plan_id"] = data["plan"]
        if data.get("subscription_status") == "NONE":
            filters["subscription__isnull"] = True
        elif "subscription_status" in data:
            filters["subscription__status"] = data["subscription_status"]
        return filters


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    """What a Company Admin sees of their plan."""

    class Meta:
        model = Plan
        fields = (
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
        )
        read_only_fields = fields


SUBSCRIPTION_STATE_FIELDS = (
    "status",
    "billing_cycle",
    "starts_at",
    "current_period_start",
    "current_period_end",
    "trial_ends_at",
    "grace_period_ends_at",
    "cancel_at_period_end",
    "ended_at",
    "allows_changes",
)


ALLOWS_CHANGES_HELP = (
    "False once the subscription has ended: the organization's data stays readable, but tickets, replies, "
    "files, categories, invitations and automation settings can't be added or changed."
)


class TenantSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    allows_changes = serializers.BooleanField(read_only=True, help_text=ALLOWS_CHANGES_HELP)

    class Meta:
        model = OrganizationSubscription
        fields = ("plan", *SUBSCRIPTION_STATE_FIELDS)
        read_only_fields = fields


class SubscriptionSerializer(serializers.ModelSerializer):
    organization = PlatformOrganizationSummarySerializer(read_only=True)
    plan = PlanSummarySerializer(read_only=True)
    allows_changes = serializers.BooleanField(read_only=True, help_text=ALLOWS_CHANGES_HELP)

    class Meta:
        model = OrganizationSubscription
        fields = ("id", "organization", "plan", *SUBSCRIPTION_STATE_FIELDS, "created_at", "updated_at")
        read_only_fields = fields


class SubscriptionCreateSerializer(serializers.Serializer):
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.all())
    plan = serializers.PrimaryKeyRelatedField(queryset=Plan.objects.all(), help_text="An active plan.")
    status = serializers.ChoiceField(
        choices=[SubscriptionStatus.TRIAL.value, SubscriptionStatus.ACTIVE.value], help_text="`TRIAL` or `ACTIVE`."
    )
    billing_cycle = serializers.ChoiceField(choices=BillingCycle.choices)
    starts_at = serializers.DateTimeField(required=False, help_text="Defaults to now.")
    current_period_start = serializers.DateTimeField(required=False)
    current_period_end = serializers.DateTimeField(
        required=False,
        help_text="Monthly and yearly ACTIVE subscriptions without period dates get one billing period from starts_at.",
    )
    trial_ends_at = serializers.DateTimeField(required=False, help_text="Required for `TRIAL`.")


class SubscriptionUpdateSerializer(serializers.Serializer):
    plan = serializers.PrimaryKeyRelatedField(
        queryset=Plan.objects.all(), required=False, help_text="A new plan must be active."
    )
    status = serializers.ChoiceField(
        choices=SubscriptionStatus.choices,
        required=False,
        help_text=(
            "TRIAL can become ACTIVE or EXPIRED; ACTIVE can become PAST_DUE or EXPIRED; PAST_DUE can become "
            "ACTIVE or EXPIRED. Use cancel and renew for the rest."
        ),
    )
    billing_cycle = serializers.ChoiceField(choices=BillingCycle.choices, required=False)
    current_period_start = serializers.DateTimeField(required=False, allow_null=True)
    current_period_end = serializers.DateTimeField(required=False, allow_null=True)
    trial_ends_at = serializers.DateTimeField(required=False, help_text="Extends or shortens a trial.")
    grace_period_ends_at = serializers.DateTimeField(
        required=False, allow_null=True, help_text="Required when the status becomes `PAST_DUE`."
    )


class SubscriptionCancelSerializer(serializers.Serializer):
    at_period_end = serializers.BooleanField(
        help_text=(
            "`true`: access continues until the current billing period ends. `false`: access ends now."
        )
    )


class SubscriptionFilterSerializer(serializers.Serializer):
    plan = serializers.IntegerField(required=False, min_value=1, help_text="Plan ID.")
    status = serializers.ChoiceField(choices=SubscriptionStatus.choices, required=False)
    billing_cycle = serializers.ChoiceField(choices=BillingCycle.choices, required=False)

    def filters(self):
        lookups = {"plan": "plan_id", "status": "status", "billing_cycle": "billing_cycle"}
        return {lookups[name]: value for name, value in self.validated_data.items()}


class PlatformMemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    account_is_active = serializers.BooleanField(
        source="user.is_active", read_only=True, help_text="False for unverified or disabled accounts."
    )
    joined_at = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "email", "first_name", "last_name", "role", "is_active", "account_is_active", "joined_at")
        read_only_fields = fields


class PlatformMemberFilterSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=MembershipRole.choices, required=False)
    is_active = serializers.BooleanField(required=False, help_text="Membership status.")


class LimitUsageSerializer(serializers.Serializer):
    used = serializers.IntegerField()
    limit = serializers.IntegerField(allow_null=True, help_text="Empty means unlimited.")


class StaffUsageSerializer(LimitUsageSerializer):
    pending_invitations = serializers.IntegerField(help_text="Count towards the limit when inviting.")


class FeaturesSerializer(serializers.Serializer):
    attachments = serializers.BooleanField()
    automation = serializers.BooleanField()
    sla = serializers.BooleanField()


class UsageSerializer(serializers.Serializer):
    has_subscription = serializers.BooleanField(help_text="Organizations without a subscription have no limits.")
    allows_changes = serializers.BooleanField()
    month_start = serializers.DateTimeField(help_text="Start of the current calendar month (UTC) for monthly_tickets.")
    staff_members = StaffUsageSerializer(help_text="Active Company Admins and Support Agents.")
    monthly_tickets = LimitUsageSerializer()
    storage_bytes = LimitUsageSerializer(help_text="Total size of ticket attachments.")
    features = FeaturesSerializer(help_text="What the plan includes.")


class MemberCountsSerializer(serializers.Serializer):
    admins = serializers.IntegerField(help_text="Active Company Admins.")
    agents = serializers.IntegerField(help_text="Active Support Agents.")
    customers = serializers.IntegerField(help_text="Active customers.")
    inactive = serializers.IntegerField(help_text="Deactivated memberships, any role.")


class TicketCountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    open = serializers.IntegerField(help_text="OPEN, IN_PROGRESS or WAITING_ON_CUSTOMER.")
    resolved = serializers.IntegerField()
    closed = serializers.IntegerField()
    created_this_month = serializers.IntegerField(help_text="Since month_start (UTC).")


class OrganizationDetailSerializer(serializers.ModelSerializer):
    """The view attaches member_counts, ticket_counts, usage_summary and recent_activity."""

    portal_url = serializers.CharField(read_only=True)
    subscription = SubscriptionSerializer(read_only=True, allow_null=True)
    members = MemberCountsSerializer(source="member_counts", read_only=True)
    tickets = TicketCountsSerializer(source="ticket_counts", read_only=True)
    usage = UsageSerializer(source="usage_summary", read_only=True)
    recent_activity = AuditLogSerializer(many=True, read_only=True, help_text="The 10 latest audit entries.")

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "email",
            "contact_number",
            "website",
            "is_active",
            "portal_url",
            "created_at",
            "updated_at",
            "subscription",
            "members",
            "tickets",
            "usage",
            "recent_activity",
        )
        read_only_fields = fields


class OrganizationStatusSerializer(serializers.Serializer):
    detail = serializers.CharField()
    changed = serializers.BooleanField(help_text="False when it was already in that state; nothing is recorded then.")
    organization = PlatformOrganizationSummarySerializer()


class CountsByStatusSerializer(serializers.Serializer):
    trial = serializers.IntegerField()
    active = serializers.IntegerField()
    past_due = serializers.IntegerField()
    cancelled = serializers.IntegerField()
    expired = serializers.IntegerField()


class PlanDistributionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    code = serializers.CharField()
    organizations = serializers.IntegerField()


class OrganizationTotalsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    active = serializers.IntegerField()
    suspended = serializers.IntegerField()
    without_subscription = serializers.IntegerField()


class UserTotalsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    active = serializers.IntegerField()


class TicketTotalsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    created_this_month = serializers.IntegerField(help_text="Since month_start (UTC).")


class DashboardSerializer(serializers.Serializer):
    month_start = serializers.DateTimeField(help_text="Start of the current calendar month (UTC).")
    organizations = OrganizationTotalsSerializer()
    users = UserTotalsSerializer(help_text="DeskFlow accounts of staff and customers; platform admins excluded.")
    tickets = TicketTotalsSerializer()
    subscriptions = CountsByStatusSerializer()
    plans = PlanDistributionSerializer(many=True, help_text="Organizations per plan, most used first.")
    recent_activity = AuditLogSerializer(many=True, help_text="The 10 latest audit entries.")
