"""Platform Admin APIs (/api/v1/platform/...) and Company Admins' plan and usage, mounted at /api/v1/."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    AuditLogListView,
    OrganizationSubscriptionView,
    OrganizationUsageView,
    PlanViewSet,
    PlatformDashboardView,
    PlatformMemberListView,
    PlatformOrganizationViewSet,
    SubscriptionViewSet,
)

platform_router = SimpleRouter(use_regex_path=False)
platform_router.register("organizations", PlatformOrganizationViewSet, basename="platform-organization")
platform_router.register("plans", PlanViewSet, basename="platform-plan")
platform_router.register("subscriptions", SubscriptionViewSet, basename="platform-subscription")

urlpatterns = [
    path("platform/dashboard/", PlatformDashboardView.as_view(), name="platform-dashboard"),
    path(
        "platform/organizations/<int:organization_id>/members/",
        PlatformMemberListView.as_view(),
        name="platform-organization-members",
    ),
    path("platform/audit-logs/", AuditLogListView.as_view(), name="platform-audit-log-list"),
    path("platform/", include(platform_router.urls)),
    path(
        "organizations/<slug:organization_slug>/subscription/",
        OrganizationSubscriptionView.as_view(),
        name="organization-subscription",
    ),
    path("organizations/<slug:organization_slug>/usage/", OrganizationUsageView.as_view(), name="organization-usage"),
]
