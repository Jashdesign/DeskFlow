from django.contrib import admin
from django.urls import include, path

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from config.views import HealthCheckView


urlpatterns = [
    # Django Admin
    path('admin/', admin.site.urls),

    # Health Check
    path('api/health/', HealthCheckView.as_view(), name='health-check'),

    # Authentication APIs (login, refresh, logout, password reset, me)
    path('api/v1/auth/', include('apps.accounts.urls')),

    # Company registration, employee management and invitations
    # (/api/v1/organizations/... and /api/v1/invitations/accept/)
    path('api/v1/', include('apps.organizations.urls')),

    # Ticket categories, staff tickets and the customer portal
    # (/api/v1/organizations/<slug>/... and /api/v1/public/<slug>/...)
    path('api/v1/', include('apps.tickets.urls')),

    # In-app notifications and notification preferences, for staff and customers
    path('api/v1/', include('apps.notifications.urls')),

    # Automation settings and category assignment rules (Company Admins)
    path('api/v1/', include('apps.automation.urls')),

    # Platform administration (/api/v1/platform/...) and each organisation's
    # plan and usage (/api/v1/organizations/<slug>/subscription/ and usage/)
    path('api/v1/', include('apps.platform_admin.urls')),

    # API documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='api-schema'), name='api-docs'),
]
