"""Notification APIs, mounted at /api/v1/ by config/urls.py."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    CustomerNotificationPreferenceView,
    CustomerNotificationViewSet,
    StaffNotificationPreferenceView,
    StaffNotificationViewSet,
)

staff_router = SimpleRouter(use_regex_path=False)
staff_router.register("notifications", StaffNotificationViewSet, basename="organization-notification")

customer_router = SimpleRouter(use_regex_path=False)
customer_router.register("notifications", CustomerNotificationViewSet, basename="customer-notification")

urlpatterns = [
    path("organizations/<slug:organization_slug>/", include(staff_router.urls)),
    path(
        "organizations/<slug:organization_slug>/notification-preferences/",
        StaffNotificationPreferenceView.as_view(),
        name="organization-notification-preferences",
    ),
    path("public/<slug:organization_slug>/", include(customer_router.urls)),
    path(
        "public/<slug:organization_slug>/notification-preferences/",
        CustomerNotificationPreferenceView.as_view(),
        name="customer-notification-preferences",
    ),
]
