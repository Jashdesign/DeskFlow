"""Organisation APIs, mounted at /api/v1/ by config/urls.py."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    CompanyRegistrationView,
    EmailVerificationView,
    EmployeeViewSet,
    InvitationAcceptView,
    InvitationViewSet,
)

# Staff-facing, per organisation: /api/v1/organizations/<organization_slug>/...
tenant_router = SimpleRouter(use_regex_path=False)
tenant_router.register("members", EmployeeViewSet, basename="organization-member")
tenant_router.register("invitations", InvitationViewSet, basename="organization-invitation")

urlpatterns = [
    path(
        "organizations/register/",
        CompanyRegistrationView.as_view(),
        name="organization-register",
    ),
    path(
        "organizations/verify-email/",
        EmailVerificationView.as_view(),
        name="organization-verify-email",
    ),
    path("organizations/<slug:organization_slug>/", include(tenant_router.urls)),
    path("invitations/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
]
