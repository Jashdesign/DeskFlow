"""Ticket APIs, mounted at /api/v1/ by config/urls.py."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    CategoryViewSet,
    CustomerTicketViewSet,
    PublicCategoryListView,
    StaffTicketViewSet,
    TicketSubmissionCheckView,
    TicketSubmissionConfirmView,
    TicketSubmissionView,
)

# Staff-facing, per organisation: /api/v1/organizations/<organization_slug>/...
staff_router = SimpleRouter(use_regex_path=False)
staff_router.register("categories", CategoryViewSet, basename="organization-category")
staff_router.register("tickets", StaffTicketViewSet, basename="organization-ticket")

# Customer portal: /api/v1/public/<organization_slug>/...
customer_router = SimpleRouter(use_regex_path=False)
customer_router.register("tickets", CustomerTicketViewSet, basename="customer-ticket")

urlpatterns = [
    path("organizations/<slug:organization_slug>/", include(staff_router.urls)),
    path(
        "public/<slug:organization_slug>/categories/",
        PublicCategoryListView.as_view(),
        name="public-category-list",
    ),
    path(
        "public/<slug:organization_slug>/ticket-submissions/",
        TicketSubmissionView.as_view(),
        name="ticket-submission",
    ),
    path(
        "public/<slug:organization_slug>/ticket-submissions/confirm/",
        TicketSubmissionConfirmView.as_view(),
        name="ticket-submission-confirm",
    ),
    path(
        "public/<slug:organization_slug>/ticket-submissions/check/",
        TicketSubmissionCheckView.as_view(),
        name="ticket-submission-check",
    ),
    path("public/<slug:organization_slug>/", include(customer_router.urls)),
]
