from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.generics import GenericAPIView, ListAPIView, RetrieveAPIView
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.serializers import DetailSerializer
from apps.accounts.views import NOT_AUTHENTICATED_401, TOO_MANY_REQUESTS_429
from apps.organizations.mixins import OrganizationContextMixin
from apps.organizations.models import EMPLOYEE_ROLES, Membership, MembershipRole, Organization
from apps.organizations.permissions import IsOrganizationAdmin
from apps.organizations.views import ADMIN_ERRORS, ADMIN_ONLY
from apps.tickets.models import Ticket, TicketStatus

from . import access, services
from .models import OrganizationSubscription, Plan, PlatformAuditLog, SubscriptionStatus
from .permissions import IsPlatformAdmin
from .serializers import (
    PLAN_CODE_TAKEN,
    AuditLogFilterSerializer,
    AuditLogSerializer,
    DashboardSerializer,
    OrganizationDetailSerializer,
    OrganizationFilterSerializer,
    OrganizationListSerializer,
    OrganizationStatusSerializer,
    PlanSerializer,
    PlanUpdateSerializer,
    PlatformMemberFilterSerializer,
    PlatformMemberSerializer,
    SubscriptionCancelSerializer,
    SubscriptionCreateSerializer,
    SubscriptionFilterSerializer,
    SubscriptionSerializer,
    SubscriptionUpdateSerializer,
    TenantSubscriptionSerializer,
    UsageSerializer,
)

User = get_user_model()

DASHBOARD_TAG = "platform: dashboard"
ORGANIZATIONS_TAG = "platform: organizations"
PLANS_TAG = "platform: plans"
SUBSCRIPTIONS_TAG = "platform: subscriptions"
AUDIT_TAG = "platform: audit log"
TENANT_TAG = "plan and usage"

PLATFORM_ONLY = (
    "\n\n**Access:** JWT access token of an active DeskFlow platform administrator (superuser). "
    "No organization membership is needed; staff-only (`is_staff`) accounts get 403."
)
OPEN_STATUSES = (TicketStatus.OPEN, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_ON_CUSTOMER)
RECENT_ACTIVITY = 10

PLATFORM_ERRORS = {
    401: NOT_AUTHENTICATED_401,
    403: OpenApiResponse(
        response=DetailSerializer,
        description="Not a platform administrator.",
        examples=[
            OpenApiExample("Not platform admin", value={"detail": "Only DeskFlow platform administrators can do this."})
        ],
    ),
    429: TOO_MANY_REQUESTS_429,
}
NOT_FOUND_404 = OpenApiResponse(response=DetailSerializer, description="No such record.")


def validation_error(exc):
    """A service's Django ValidationError as a 400 response, keyed by field."""
    return ValidationError(exc.message_dict)


def count_of(rows):
    """A correlated COUNT subquery per organisation, so several counts don't multiply each other's rows."""
    counted = rows.order_by().values("organization").annotate(count=Count("pk")).values("count")
    return Coalesce(Subquery(counted), 0)


class PlatformAdminView:
    permission_classes = [IsPlatformAdmin]
    throttle_scope = "user"


class ExpiresLapsedSubscriptions:
    """Stores EXPIRED on lapsed trials and grace periods before showing subscription statuses."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        OrganizationSubscription.objects.expire_lapsed()


@extend_schema_view(
    get=extend_schema(
        tags=[DASHBOARD_TAG],
        summary="Platform dashboard",
        description=(
            "Platform-wide totals counted from the database: organizations (active, suspended, without "
            "subscription), user accounts (platform admins excluded), tickets in total and since the start "
            "of the current calendar month in UTC (`month_start`), subscriptions by status, organizations per "
            "plan, and the 10 latest audit entries." + PLATFORM_ONLY
        ),
        responses={200: DashboardSerializer, **PLATFORM_ERRORS},
    ),
)
class PlatformDashboardView(ExpiresLapsedSubscriptions, PlatformAdminView, GenericAPIView):
    serializer_class = DashboardSerializer

    def get(self, request, *args, **kwargs):
        month_start = access.month_start()
        organizations = Organization.objects.aggregate(
            total=Count("pk"),
            active=Count("pk", filter=Q(is_active=True)),
            without_subscription=Count("pk", filter=Q(subscription__isnull=True)),
        )
        organizations["suspended"] = organizations["total"] - organizations["active"]
        statuses = dict(OrganizationSubscription.objects.values_list("status").annotate(count=Count("pk")))
        data = {
            "month_start": month_start,
            "organizations": organizations,
            "users": User.objects.filter(is_superuser=False).aggregate(
                total=Count("pk"), active=Count("pk", filter=Q(is_active=True))
            ),
            "tickets": Ticket.objects.aggregate(
                total=Count("pk"), created_this_month=Count("pk", filter=Q(created_at__gte=month_start))
            ),
            "subscriptions": {value.lower(): statuses.get(value, 0) for value in SubscriptionStatus.values},
            "plans": Plan.objects.annotate(organizations=Count("subscriptions"))
            .order_by("-organizations", "name", "pk")
            .values("id", "name", "code", "organizations"),
            "recent_activity": PlatformAuditLog.objects.with_target_name()
            .select_related("actor", "organization")
            .order_by("-created_at", "-pk")[:RECENT_ACTIVITY],
        }
        return Response(DashboardSerializer(data).data)


@extend_schema_view(
    list=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="List organizations",
        description=(
            "Every registered organization, newest first, with its active staff (Company Admins and Support "
            "Agents), active customers, tickets, plan and subscription status. Paginated (20 per page).\n\n"
            "`search` matches the name, slug and email; `ordering` accepts `name`, `created_at` and their "
            "`-` forms." + PLATFORM_ONLY
        ),
        parameters=[OrganizationFilterSerializer],
        responses={200: OrganizationListSerializer, 400: OpenApiResponse(description="Invalid filter."), **PLATFORM_ERRORS},
    ),
    retrieve=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Get an organization",
        description=(
            "Profile, status, subscription, member and ticket counts, plan usage (staff, tickets this month, "
            "attachment storage) and the 10 latest audit entries about it. No credentials or tokens are "
            "included." + PLATFORM_ONLY
        ),
        responses={200: OrganizationDetailSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
)
class PlatformOrganizationViewSet(
    ExpiresLapsedSubscriptions, PlatformAdminView, ListModelMixin, RetrieveModelMixin, GenericViewSet
):
    """Global organisation management. Organisations are never deleted here."""

    queryset = Organization.objects.select_related("subscription__plan")
    lookup_url_kwarg = "organization_id"
    lookup_value_converter = "int"
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "slug", "email"]
    ordering_fields = ["name", "created_at"]
    ordering = ["-created_at", "-pk"]

    def get_serializer_class(self):
        return OrganizationListSerializer if self.action == "list" else OrganizationDetailSerializer

    def get_queryset(self):
        organizations = super().get_queryset()
        if self.action == "list":
            filters = OrganizationFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            organizations = organizations.filter(**filters.filters()).annotate(
                active_staff_count=count_of(
                    Membership.objects.filter(organization=OuterRef("pk"), role__in=EMPLOYEE_ROLES, is_active=True)
                ),
                customer_count=count_of(
                    Membership.objects.filter(
                        organization=OuterRef("pk"), role=MembershipRole.CUSTOMER, is_active=True
                    )
                ),
                ticket_count=count_of(Ticket.objects.filter(organization=OuterRef("pk"))),
            )
        return organizations

    def retrieve(self, request, *args, **kwargs):
        organization = self.get_object()
        month_start = access.month_start()
        active = Q(is_active=True)
        organization.member_counts = Membership.objects.filter(organization=organization).aggregate(
            admins=Count("pk", filter=active & Q(role=MembershipRole.ADMIN)),
            agents=Count("pk", filter=active & Q(role=MembershipRole.AGENT)),
            customers=Count("pk", filter=active & Q(role=MembershipRole.CUSTOMER)),
            inactive=Count("pk", filter=Q(is_active=False)),
        )
        organization.ticket_counts = Ticket.objects.filter(organization=organization).aggregate(
            total=Count("pk"),
            open=Count("pk", filter=Q(status__in=OPEN_STATUSES)),
            resolved=Count("pk", filter=Q(status=TicketStatus.RESOLVED)),
            closed=Count("pk", filter=Q(status=TicketStatus.CLOSED)),
            created_this_month=Count("pk", filter=Q(created_at__gte=month_start)),
        )
        organization.usage_summary = access.usage(organization.pk)
        organization.recent_activity = (
            organization.platform_audit_logs.with_target_name()
            .select_related("actor", "organization")
            .order_by("-created_at", "-pk")[:RECENT_ACTIVITY]
        )
        return Response(self.get_serializer(organization).data)

    def _set_active(self, is_active):
        organization, changed = services.set_organization_active(self.get_object(), is_active, self.request.user)
        state = "active" if is_active else "suspended"
        detail = f"{organization.name} is {'now' if changed else 'already'} {state}."
        return Response(
            OrganizationStatusSerializer({"detail": detail, "changed": changed, "organization": organization}).data
        )

    @extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Suspend an organization",
        description=(
            "Set `is_active` to false. Every organization endpoint then answers 404 for it, so its staff and "
            "customers lose access. Nothing is deleted: user accounts, memberships, tickets and files are kept, "
            "and reactivation restores access. Suspending a suspended organization changes and records "
            "nothing." + PLATFORM_ONLY
        ),
        request=None,
        responses={200: OrganizationStatusSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def suspend(self, request, *args, **kwargs):
        return self._set_active(False)

    @extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Activate an organization",
        description=(
            "Restore a suspended organization's access, with its memberships, tickets and history as they "
            "were. Activating an active organization changes and records nothing." + PLATFORM_ONLY
        ),
        request=None,
        responses={200: OrganizationStatusSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def activate(self, request, *args, **kwargs):
        return self._set_active(True)


@extend_schema_view(
    get=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="List an organization's members",
        description=(
            "Read-only: every membership of the organization (Company Admins, Support Agents and customers), by "
            "role, with membership and account status. Roles are managed by the organization itself. Paginated "
            "(20 per page); `search` matches first name, last name and email." + PLATFORM_ONLY
        ),
        parameters=[PlatformMemberFilterSerializer],
        responses={200: PlatformMemberSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
)
class PlatformMemberListView(PlatformAdminView, ListAPIView):
    serializer_class = PlatformMemberSerializer
    filter_backends = [SearchFilter]
    search_fields = ["user__first_name", "user__last_name", "user__email"]

    def get_queryset(self):
        organization = get_object_or_404(Organization, pk=self.kwargs["organization_id"])
        filters = PlatformMemberFilterSerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        return (
            Membership.objects.filter(organization=organization, **filters.validated_data)
            .select_related("user")
            .order_by("role", "user__email", "pk")
        )


PLAN_400 = OpenApiResponse(
    description="Validation failed. Errors are keyed by field.",
    examples=[
        OpenApiExample("Duplicate code", value={"code": [PLAN_CODE_TAKEN]}),
        OpenApiExample("Missing currency", value={"currency": ["Set the currency of the prices."]}),
        OpenApiExample("Default plan", value={"is_active": [services.DEFAULT_PLAN_PROTECTED]}),
    ],
)


@extend_schema_view(
    list=extend_schema(
        tags=[PLANS_TAG],
        summary="List plans",
        description=(
            "All plans, the default first, then active ones by name, with how many organizations use each. "
            "Paginated (20 per page)." + PLATFORM_ONLY
        ),
        responses={200: PlanSerializer, **PLATFORM_ERRORS},
    ),
    retrieve=extend_schema(
        tags=[PLANS_TAG],
        summary="Get a plan",
        description="One plan with its prices, limits and features." + PLATFORM_ONLY,
        responses={200: PlanSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
    create=extend_schema(
        tags=[PLANS_TAG],
        summary="Create a plan",
        description=(
            "Prices are informational (no payments are taken) and need a currency. For each limit, empty means "
            "unlimited and 0 means none; the staff limit is at least 1. Setting `is_default` makes this the plan "
            "of newly registered organizations and unsets the previous default." + PLATFORM_ONLY
        ),
        request=PlanSerializer,
        responses={201: PlanSerializer, 400: PLAN_400, **PLATFORM_ERRORS},
    ),
    partial_update=extend_schema(
        tags=[PLANS_TAG],
        summary="Update a plan",
        description=(
            "Change any field except `code`. New limits apply to every organization on the plan at once; "
            "existing data above a lowered limit is kept. Only an active plan can be the default, and the "
            "default plan can't be deactivated: make another plan the default, or set `is_default` to false, "
            "first." + PLATFORM_ONLY
        ),
        request=PlanUpdateSerializer,
        responses={200: PlanSerializer, 400: PLAN_400, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
    destroy=extend_schema(
        tags=[PLANS_TAG],
        summary="Delete a plan",
        description=(
            "Only a plan that no subscription uses, and that isn't the default, can be deleted; deactivate it "
            "otherwise." + PLATFORM_ONLY
        ),
        responses={
            204: None,
            400: OpenApiResponse(
                description="The plan is in use or is the default plan.",
                examples=[OpenApiExample("In use", value={"non_field_errors": [services.PLAN_IN_USE]})],
            ),
            404: NOT_FOUND_404,
            **PLATFORM_ERRORS,
        },
    ),
)
class PlanViewSet(PlatformAdminView, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    queryset = Plan.objects.annotate(subscription_count=Count("subscriptions")).order_by(
        "-is_default", "-is_active", "name", "pk"
    )
    serializer_class = PlanSerializer
    lookup_url_kwarg = "plan_id"
    lookup_value_converter = "int"

    def _respond(self, plan, status_code=status.HTTP_200_OK):
        return Response(PlanSerializer(self.get_queryset().get(pk=plan.pk)).data, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = PlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            plan = services.create_plan(request.user, **serializer.validated_data)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        except IntegrityError:
            # A plan with the same code was created at the same moment.
            raise ValidationError({"code": [PLAN_CODE_TAKEN]}) from None
        return self._respond(plan, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        plan = self.get_object()
        serializer = PlanUpdateSerializer(plan, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            plan = services.update_plan(plan, serializer.validated_data, request.user)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(plan)

    def destroy(self, request, *args, **kwargs):
        try:
            services.delete_plan(self.get_object(), request.user)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        tags=[PLANS_TAG],
        summary="Deactivate a plan",
        description=(
            "Stop offering the plan: it can no longer be newly assigned. Organizations already on it keep it. "
            "The default plan can't be deactivated. Repeating the call changes nothing." + PLATFORM_ONLY
        ),
        request=None,
        responses={200: PlanSerializer, 400: PLAN_400, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        try:
            plan = services.update_plan(self.get_object(), {"is_active": False}, request.user)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(plan)


SUBSCRIPTION_400 = OpenApiResponse(
    description="Validation failed, or the change isn't allowed in the subscription's state.",
    examples=[
        OpenApiExample("Already subscribed", value={"organization": [services.ALREADY_SUBSCRIBED]}),
        OpenApiExample("Inactive plan", value={"plan": [services.PLAN_NOT_OFFERED]}),
        OpenApiExample(
            "Trial end", value={"trial_ends_at": ["A trial needs an end date after the subscription starts."]}
        ),
    ],
)


@extend_schema_view(
    list=extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="List subscriptions",
        description=(
            "Every organization's subscription, by organization name. Paginated (20 per page). `search` matches "
            "the organization's name and slug. Trials and grace periods that have run out are shown as "
            "`EXPIRED`." + PLATFORM_ONLY
        ),
        parameters=[SubscriptionFilterSerializer],
        responses={200: SubscriptionSerializer, 400: OpenApiResponse(description="Invalid filter."), **PLATFORM_ERRORS},
    ),
    retrieve=extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="Get a subscription",
        description="One subscription with its dates and whether it still allows changes." + PLATFORM_ONLY,
        responses={200: SubscriptionSerializer, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
    create=extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="Assign a subscription",
        description=(
            "Give an organization without a subscription an active plan, as a `TRIAL` (with `trial_ends_at`) or "
            "`ACTIVE`. Administered by hand: no payment is taken or recorded." + PLATFORM_ONLY
        ),
        request=SubscriptionCreateSerializer,
        responses={201: SubscriptionSerializer, 400: SUBSCRIPTION_400, **PLATFORM_ERRORS},
    ),
    partial_update=extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="Change a subscription",
        description=(
            "Change the plan (to an active one), billing cycle, billing period, trial end or grace period, or "
            "the status: `TRIAL` to `ACTIVE` or `EXPIRED`, `ACTIVE` to `PAST_DUE` (with a future "
            "`grace_period_ends_at`) or `EXPIRED`, `PAST_DUE` to `ACTIVE` or `EXPIRED`. `EXPIRED` ends access "
            "at once. Each change is recorded with its previous values." + PLATFORM_ONLY
        ),
        request=SubscriptionUpdateSerializer,
        responses={200: SubscriptionSerializer, 400: SUBSCRIPTION_400, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    ),
)
class SubscriptionViewSet(
    ExpiresLapsedSubscriptions, PlatformAdminView, ListModelMixin, RetrieveModelMixin, GenericViewSet
):
    queryset = OrganizationSubscription.objects.select_related("organization", "plan").order_by(
        "organization__name", "pk"
    )
    serializer_class = SubscriptionSerializer
    lookup_url_kwarg = "subscription_id"
    lookup_value_converter = "int"
    filter_backends = [SearchFilter]
    search_fields = ["organization__name", "organization__slug"]

    def get_queryset(self):
        subscriptions = super().get_queryset()
        if self.action == "list":
            filters = SubscriptionFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            subscriptions = subscriptions.filter(**filters.filters())
        return subscriptions

    def _respond(self, subscription, status_code=status.HTTP_200_OK):
        subscription = self.get_queryset().get(pk=subscription.pk)
        return Response(SubscriptionSerializer(subscription).data, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = SubscriptionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            subscription = services.assign_subscription(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(subscription, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        subscription = self.get_object()
        serializer = SubscriptionUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            subscription = services.update_subscription(subscription, serializer.validated_data, request.user)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(subscription)

    @extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="Cancel a subscription",
        description=(
            "With `at_period_end` true, access continues until `current_period_end` and then ends; with false, "
            "access ends now. Either way the organization's data is kept and readable, and renewing brings the "
            "subscription back." + PLATFORM_ONLY
        ),
        request=SubscriptionCancelSerializer,
        responses={200: SubscriptionSerializer, 400: SUBSCRIPTION_400, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        subscription = self.get_object()
        serializer = SubscriptionCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            subscription = services.cancel_subscription(
                subscription, at_period_end=serializer.validated_data["at_period_end"], actor=request.user
            )
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(subscription)

    @extend_schema(
        tags=[SUBSCRIPTIONS_TAG],
        summary="Renew a subscription",
        description=(
            "Make the subscription `ACTIVE` for one more billing cycle (one month or one year). A period that "
            "is still running keeps its start and ends one cycle later; otherwise a new period starts now. "
            "A trial becomes "
            "paid, a cancellation set for the period's end is undone, and a cancelled or expired subscription "
            "comes back if its plan is still active. A subscription that isn't billed becomes `ACTIVE` with no "
            "end date. No payment is taken." + PLATFORM_ONLY
        ),
        request=None,
        responses={200: SubscriptionSerializer, 400: SUBSCRIPTION_400, 404: NOT_FOUND_404, **PLATFORM_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def renew(self, request, *args, **kwargs):
        try:
            subscription = services.renew_subscription(self.get_object(), request.user)
        except DjangoValidationError as exc:
            raise validation_error(exc) from None
        return self._respond(subscription)


@extend_schema_view(
    get=extend_schema(
        tags=[AUDIT_TAG],
        summary="List platform audit log entries",
        description=(
            "Platform-level changes, newest first: organizations activated and suspended, plans created, "
            "changed, activated, deactivated and deleted, default plan changes, and subscriptions assigned, "
            "changed, cancelled and renewed. Each entry has its actor (empty for DeskFlow itself), target and "
            "the changed values. Entries can't be changed or deleted. Paginated (20 per page)." + PLATFORM_ONLY
        ),
        parameters=[AuditLogFilterSerializer],
        responses={200: AuditLogSerializer, 400: OpenApiResponse(description="Invalid filter."), **PLATFORM_ERRORS},
    ),
)
class AuditLogListView(PlatformAdminView, ListAPIView):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        filters = AuditLogFilterSerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        return (
            PlatformAuditLog.objects.filter(**filters.filters())
            .with_target_name()
            .select_related("actor", "organization")
            .order_by("-created_at", "-pk")
        )


@extend_schema_view(
    get=extend_schema(
        tags=[TENANT_TAG],
        summary="Get my organization's subscription",
        description=(
            "The organization's plan (limits, features and prices), subscription status and dates, and "
            "`allows_changes`. Read-only: subscriptions are changed by DeskFlow's platform administrators. "
            "404 when no plan is assigned, in which case no plan limits apply." + ADMIN_ONLY
        ),
        responses={200: TenantSubscriptionSerializer, **ADMIN_ERRORS},
    ),
)
class OrganizationSubscriptionView(OrganizationContextMixin, RetrieveAPIView):
    serializer_class = TenantSubscriptionSerializer
    permission_classes = [IsOrganizationAdmin]
    throttle_scope = "user"

    def get_object(self):
        subscriptions = OrganizationSubscription.objects.filter(organization=self.organization)
        subscriptions.expire_lapsed()
        subscription = subscriptions.select_related("plan").first()
        if subscription is None:
            raise NotFound("No plan has been assigned to this organization, so no plan limits apply.")
        return subscription


@extend_schema_view(
    get=extend_schema(
        tags=[TENANT_TAG],
        summary="Get my organization's usage",
        description=(
            "Current usage next to the plan's limits: active staff (with pending invitations), tickets created "
            "since the start of this calendar month in UTC, and attachment storage in bytes, plus the features "
            "the plan includes. A `limit` of null means unlimited." + ADMIN_ONLY
        ),
        responses={200: UsageSerializer, **ADMIN_ERRORS},
    ),
)
class OrganizationUsageView(OrganizationContextMixin, GenericAPIView):
    serializer_class = UsageSerializer
    permission_classes = [IsOrganizationAdmin]
    throttle_scope = "user"

    def get(self, request, *args, **kwargs):
        return Response(UsageSerializer(access.usage(self.organization.pk)).data)
