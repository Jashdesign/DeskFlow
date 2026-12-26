"""Platform Admin access: active superusers only, and no bypass of tenant permissions."""

from django.contrib.auth import get_user_model

from apps.organizations.tests.helpers import PASSWORD
from apps.organizations.tests.test_registration import registration_data
from apps.tickets.tests.helpers import organization_url, public_url

from ..models import Plan, PlatformAuditLog
from .helpers import PlatformTestCase, platform_url

User = get_user_model()


class PlatformAccessTests(PlatformTestCase):
    def setUp(self):
        super().setUp()
        plan = self.create_plan()
        subscription = self.subscribe(self.abc, plan)
        # Every platform view and action, with a method it accepts.
        self.endpoints = [
            ("get", platform_url("dashboard/")),
            ("get", platform_url("organizations/")),
            ("get", platform_url(f"organizations/{self.abc.pk}/")),
            ("get", platform_url(f"organizations/{self.abc.pk}/members/")),
            ("post", platform_url(f"organizations/{self.abc.pk}/suspend/")),
            ("post", platform_url(f"organizations/{self.abc.pk}/activate/")),
            ("get", platform_url("plans/")),
            ("post", platform_url("plans/")),
            ("get", platform_url(f"plans/{plan.pk}/")),
            ("patch", platform_url(f"plans/{plan.pk}/")),
            ("delete", platform_url(f"plans/{plan.pk}/")),
            ("post", platform_url(f"plans/{plan.pk}/deactivate/")),
            ("get", platform_url("subscriptions/")),
            ("post", platform_url("subscriptions/")),
            ("get", platform_url(f"subscriptions/{subscription.pk}/")),
            ("patch", platform_url(f"subscriptions/{subscription.pk}/")),
            ("post", platform_url(f"subscriptions/{subscription.pk}/cancel/")),
            ("post", platform_url(f"subscriptions/{subscription.pk}/renew/")),
            ("get", platform_url("audit-logs/")),
        ]

    def assertEveryEndpointRefuses(self, status_code):
        for method, url in self.endpoints:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, {"is_active": False, "at_period_end": False}, format="json")
                self.assertEqual(response.status_code, status_code)
        # The refused requests changed nothing.
        self.abc.refresh_from_db()
        self.assertTrue(self.abc.is_active)
        self.assertTrue(Plan.objects.get().is_active)
        self.assertFalse(PlatformAuditLog.objects.exists())

    def test_anonymous_requests_get_401(self):
        self.assertEveryEndpointRefuses(401)

    def test_staff_flag_alone_is_not_platform_access(self):
        self.authenticate(self.staff_only)

        self.assertEveryEndpointRefuses(403)
        response = self.client.get(platform_url("dashboard/"))
        self.assertEqual(response.json(), {"detail": "Only DeskFlow platform administrators can do this."})

    def test_organization_members_get_403(self):
        for membership in (self.abc_admin, self.abc_agent, self.abc_customer):
            with self.subTest(role=membership.role):
                self.authenticate(membership.user)
                self.assertEveryEndpointRefuses(403)

    def test_inactive_superuser_is_refused(self):
        inactive = User.objects.create_superuser(email="former@deskflow.test", password=PASSWORD)
        inactive.is_active = False
        inactive.save()
        # JWT authentication already refuses inactive accounts; the permission
        # checks again for any other way of authenticating.
        self.client.force_authenticate(inactive)

        self.assertEqual(self.client.get(platform_url("dashboard/")).status_code, 403)

    def test_platform_admin_gets_no_tenant_access(self):
        self.as_platform_admin()

        self.assertEqual(self.client.get(platform_url("dashboard/")).status_code, 200)
        for url in (
            organization_url(self.abc, "members/"),
            organization_url(self.abc, "tickets/"),
            organization_url(self.abc, "subscription/"),
            organization_url(self.abc, "usage/"),
            public_url(self.abc, "tickets/"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_registration_cannot_create_platform_admins(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/api/v1/organizations/register/",
                {**registration_data(), "is_superuser": True, "is_staff": True},
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.content)
        user = User.objects.get(email__iexact="jane.doe@acme.com")
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
