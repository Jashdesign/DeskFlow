"""Organisation APIs, mounted at /api/v1/ by config/urls.py."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    CompanyRegistrationView,
    CurrentMembershipView,
    EmailVerificationView,
    EmployeeViewSet,
    InvitationAcceptView,
    InvitationCheckView,
    InvitationViewSet,
    PublicOrganizationView,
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
    path(
        "organizations/<slug:organization_slug>/membership/",
        CurrentMembershipView.as_view(),
        name="organization-membership",
    ),
    path("organizations/<slug:organization_slug>/", include(tenant_router.urls)),
    path("invitations/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
    path("invitations/check/", InvitationCheckView.as_view(), name="invitation-check"),
    path(
        "public/<slug:organization_slug>/organization/",
        PublicOrganizationView.as_view(),
        name="public-organization",
    ),
]
