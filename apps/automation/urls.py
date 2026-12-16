"""Automation APIs (Company Admins), mounted at /api/v1/ by config/urls.py."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import AssignmentRuleViewSet, AutomationSettingsView

router = SimpleRouter(use_regex_path=False)
router.register("assignment-rules", AssignmentRuleViewSet, basename="automation-assignment-rule")

urlpatterns = [
    path(
        "organizations/<slug:organization_slug>/automation/settings/",
        AutomationSettingsView.as_view(),
        name="automation-settings",
    ),
    path("organizations/<slug:organization_slug>/automation/", include(router.urls)),
]
