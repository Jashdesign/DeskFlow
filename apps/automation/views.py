from django.db import transaction
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.mixins import DestroyModelMixin, ListModelMixin
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.organizations.mixins import OrganizationContextMixin, OrganizationScopedMixin
from apps.organizations.permissions import IsOrganizationAdmin
from apps.organizations.views import ADMIN_ERRORS, ADMIN_ONLY, READ_ONLY_403
from apps.platform_admin.permissions import SubscriptionAllowsChanges

from . import services
from .models import CategoryAssignmentRule, OrganizationAutomationSettings
from .serializers import (
    RULE_EXISTS,
    AssignmentRuleSerializer,
    AssignmentRuleWriteSerializer,
    AutomationSettingsSerializer,
)

AUTOMATION_TAG = "automation"

RULE_400 = OpenApiResponse(
    description="Invalid category or assignee, or the category already has an active rule.",
    examples=[
        OpenApiExample("Duplicate", value={"category": [RULE_EXISTS]}),
        OpenApiExample(
            "Not an employee",
            value={"assignee": ["Select an active Company Admin or Support Agent of this organization."]},
        ),
    ],
)


@extend_schema_view(
    get=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="Get automation settings",
        description=(
            "The organization's automation switches and timings. Defaults: automation, "
            "category assignment, SLAs (first response 24 hours, resolution 5 days), "
            "SLA escalation and customer reminders (after 2 days) are on; automatic "
            "closing (after 7 days) is off. All times are calendar time in UTC, "
            "without business hours or holidays.\n\nFeatures the organization's plan "
            "doesn't include (see `usage/`) stay off whatever these switches say." + ADMIN_ONLY
        ),
        responses={200: AutomationSettingsSerializer, **ADMIN_ERRORS},
    ),
    patch=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="Update automation settings",
        description=(
            "Change any of the settings. Ranges: first-response SLA 15 minutes to 30 "
            "days, resolution SLA 15 minutes to 90 days (not shorter than first "
            "response), reminder 60 minutes to 30 days, automatic closing 1 to 90 days. "
            "New timings apply to deadlines that start after the change: SLA deadlines "
            "are fixed when a ticket is created, reminder and closing deadlines when the "
            "ticket starts waiting or is resolved. Turning a feature off stops its "
            "pending actions." + READ_ONLY_403 + ADMIN_ONLY
        ),
        request=AutomationSettingsSerializer,
        responses={
            200: AutomationSettingsSerializer,
            400: OpenApiResponse(
                description="A value is out of range.",
                examples=[
                    OpenApiExample(
                        "Too short",
                        value={"first_response_sla_minutes": ["Ensure this value is greater than or equal to 15."]},
                    ),
                ],
            ),
            **ADMIN_ERRORS,
        },
    ),
)
class AutomationSettingsView(OrganizationContextMixin, GenericAPIView):
    serializer_class = AutomationSettingsSerializer
    permission_classes = [IsOrganizationAdmin, SubscriptionAllowsChanges]
    throttle_scope = "user"

    def get(self, request, *args, **kwargs):
        return Response(self.get_serializer(services.settings_for(self.organization)).data)

    def patch(self, request, *args, **kwargs):
        services.settings_for(self.organization)
        with transaction.atomic():
            # Locked, so two admins' changes can't overwrite each other's fields.
            automation_settings = OrganizationAutomationSettings.objects.select_for_update().get(
                organization=self.organization
            )
            serializer = self.get_serializer(automation_settings, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="List category assignment rules",
        description=(
            "Rules that assign new tickets in a category to an employee, by category "
            "name. Paginated (20 per page)." + ADMIN_ONLY
        ),
        responses={200: AssignmentRuleSerializer, **ADMIN_ERRORS},
    ),
    create=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="Create a category assignment rule",
        description=(
            "New tickets in `category` will be assigned to `assignee` (when category "
            "assignment is on). A category can have one active rule. If the assignee is "
            "deactivated later, new tickets stay unassigned instead." + READ_ONLY_403 + ADMIN_ONLY
        ),
        request=AssignmentRuleWriteSerializer,
        responses={201: AssignmentRuleSerializer, 400: RULE_400, **ADMIN_ERRORS},
    ),
    partial_update=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="Update a category assignment rule",
        description="Change the category, the assignee or `is_active`." + READ_ONLY_403 + ADMIN_ONLY,
        request=AssignmentRuleWriteSerializer,
        responses={200: AssignmentRuleSerializer, 400: RULE_400, **ADMIN_ERRORS},
    ),
    destroy=extend_schema(
        tags=[AUTOMATION_TAG],
        summary="Delete a category assignment rule",
        description="Tickets it already assigned keep their assignee." + READ_ONLY_403 + ADMIN_ONLY,
        responses={204: None, **ADMIN_ERRORS},
    ),
)
class AssignmentRuleViewSet(OrganizationScopedMixin, ListModelMixin, DestroyModelMixin, GenericViewSet):
    queryset = CategoryAssignmentRule.objects.select_related("category", "assignee__user").order_by(
        "category__name", "pk"
    )
    serializer_class = AssignmentRuleSerializer
    permission_classes = [IsOrganizationAdmin, SubscriptionAllowsChanges]
    throttle_scope = "user"
    lookup_url_kwarg = "rule_id"
    lookup_value_converter = "int"

    def create(self, request, *args, **kwargs):
        serializer = AssignmentRuleWriteSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        rule = serializer.save(organization=self.organization)
        return Response(AssignmentRuleSerializer(rule).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        serializer = AssignmentRuleWriteSerializer(
            self.get_object(), data=request.data, partial=True, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        rule = serializer.save()
        return Response(AssignmentRuleSerializer(rule).data)
