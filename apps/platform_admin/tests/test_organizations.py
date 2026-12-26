"""Global organisation management and the platform dashboard."""

from datetime import timedelta

from django.utils.dateparse import parse_datetime

from apps.organizations.models import Membership, MembershipRole, Organization
from apps.tickets.models import Ticket, TicketStatus
from apps.tickets.tests.helpers import organization_url

from ..access import month_start
from ..models import AuditAction, PlatformAuditLog, SubscriptionStatus
from .helpers import PlatformTestCase, platform_url


class OrganizationManagementTests(PlatformTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.starter = cls.create_plan("starter", max_staff_members=5, max_monthly_tickets=100)
        cls.subscribe(cls.abc, cls.starter)
        cls.add_member(cls.abc, "former@abc.com", MembershipRole.AGENT, is_active=False)

    def setUp(self):
        super().setUp()
        self.as_platform_admin()

    def organizations(self, **params):
        response = self.client.get(platform_url("organizations/"), params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_list_shows_counts_plan_and_status(self):
        self.create_ticket()
        self.create_ticket()

        data = self.organizations()

        self.assertEqual(data["count"], 2)
        xyz, abc = data["results"]  # newest first
        self.assertEqual(
            abc,
            {
                "id": self.abc.pk,
                "name": "ABC Technologies",
                "slug": self.abc.slug,
                "email": "support@abc.com",
                "is_active": True,
                "created_at": abc["created_at"],
                "active_staff_count": 2,
                "customer_count": 1,
                "ticket_count": 2,
                "plan": {"id": self.starter.pk, "name": "Starter", "code": "starter", "is_active": True},
                "subscription_status": "ACTIVE",
            },
        )
        self.assertEqual(
            (xyz["active_staff_count"], xyz["customer_count"], xyz["ticket_count"], xyz["plan"], xyz["subscription_status"]),
            (1, 0, 0, None, None),
        )

    def test_search_filters_and_ordering(self):
        Organization.objects.filter(pk=self.xyz.pk).update(is_active=False)

        def names(**params):
            return [organization["name"] for organization in self.organizations(**params)["results"]]

        self.assertEqual(names(search="xyz"), ["XYZ Solutions"])
        self.assertEqual(names(search="support@abc"), ["ABC Technologies"])
        self.assertEqual(names(search=self.abc.slug), ["ABC Technologies"])
        self.assertEqual(names(is_active="false"), ["XYZ Solutions"])
        self.assertEqual(names(plan=self.starter.pk), ["ABC Technologies"])
        self.assertEqual(names(subscription_status="ACTIVE"), ["ABC Technologies"])
        self.assertEqual(names(subscription_status="NONE"), ["XYZ Solutions"])
        self.assertEqual(names(ordering="name"), ["ABC Technologies", "XYZ Solutions"])
        self.assertEqual(names(ordering="-name"), ["XYZ Solutions", "ABC Technologies"])
        response = self.client.get(platform_url("organizations/"), {"subscription_status": "LOST"})
        self.assertEqual(response.status_code, 400)

    def test_detail_shows_members_tickets_usage_and_activity(self):
        self.create_ticket()
        self.create_ticket(status=TicketStatus.RESOLVED)
        self.client.post(platform_url(f"organizations/{self.abc.pk}/suspend/"))
        self.client.post(platform_url(f"organizations/{self.abc.pk}/activate/"))

        response = self.client.get(platform_url(f"organizations/{self.abc.pk}/"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["members"], {"admins": 1, "agents": 1, "customers": 1, "inactive": 1})
        self.assertEqual(
            data["tickets"], {"total": 2, "open": 1, "resolved": 1, "closed": 0, "created_this_month": 2}
        )
        self.assertEqual(data["usage"]["staff_members"], {"used": 2, "pending_invitations": 0, "limit": 5})
        self.assertEqual(data["usage"]["monthly_tickets"], {"used": 2, "limit": 100})
        self.assertEqual(data["subscription"]["plan"]["code"], "starter")
        self.assertEqual(
            [entry["action"] for entry in data["recent_activity"]],
            [AuditAction.ORGANIZATION_ACTIVATED, AuditAction.ORGANIZATION_SUSPENDED],
        )
        self.assertNotIn("password", response.content.decode())

    def test_members_are_read_only_and_filterable(self):
        url = platform_url(f"organizations/{self.abc.pk}/members/")

        data = self.client.get(url).json()
        self.assertEqual(data["count"], 4)
        admin = next(member for member in data["results"] if member["email"] == "admin@abc.com")
        self.assertEqual(
            admin,
            {
                "id": self.abc_admin.pk,
                "email": "admin@abc.com",
                "first_name": "Alice",
                "last_name": "Admin",
                "role": "ADMIN",
                "is_active": True,
                "account_is_active": True,
                "joined_at": admin["joined_at"],
            },
        )
        self.assertEqual([m["email"] for m in self.client.get(url, {"role": "CUSTOMER"}).json()["results"]], ["customer@abc.com"])
        self.assertEqual([m["email"] for m in self.client.get(url, {"is_active": "false"}).json()["results"]], ["former@abc.com"])
        self.assertEqual([m["email"] for m in self.client.get(url, {"search": "bob"}).json()["results"]], ["agent@abc.com"])
        self.assertEqual(self.client.post(url, {"email": "new@abc.com"}).status_code, 405)

    def test_suspension_blocks_tenant_access_and_keeps_every_record(self):
        ticket = self.create_ticket()

        response = self.client.post(platform_url(f"organizations/{self.abc.pk}/suspend/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "detail": "ABC Technologies is now suspended.",
                "changed": True,
                "organization": {"id": self.abc.pk, "name": "ABC Technologies", "slug": self.abc.slug, "is_active": False},
            },
        )
        entry = PlatformAuditLog.objects.get()
        self.assertEqual(
            (entry.action, entry.actor, entry.organization, entry.target_id, entry.previous_values, entry.new_values),
            (AuditAction.ORGANIZATION_SUSPENDED, self.platform_admin, self.abc, self.abc.pk, {"is_active": True}, {"is_active": False}),
        )
        self.authenticate(self.abc_admin.user)
        self.assertEqual(self.client.get(organization_url(self.abc, "tickets/")).status_code, 404)
        # Nothing is deleted or deactivated besides the organisation itself.
        self.assertTrue(Ticket.objects.filter(pk=ticket.pk).exists())
        self.assertEqual(Membership.objects.filter(organization=self.abc, is_active=True).count(), 3)
        self.abc_admin.user.refresh_from_db()
        self.assertTrue(self.abc_admin.user.is_active)

    def test_suspend_and_activate_are_idempotent(self):
        suspend_url = platform_url(f"organizations/{self.abc.pk}/suspend/")
        activate_url = platform_url(f"organizations/{self.abc.pk}/activate/")

        self.assertTrue(self.client.post(suspend_url).json()["changed"])
        again = self.client.post(suspend_url).json()
        self.assertEqual((again["changed"], again["detail"]), (False, "ABC Technologies is already suspended."))
        self.assertTrue(self.client.post(activate_url).json()["changed"])
        self.assertFalse(self.client.post(activate_url).json()["changed"])

        self.assertEqual(
            list(PlatformAuditLog.objects.order_by("pk").values_list("action", flat=True)),
            [AuditAction.ORGANIZATION_SUSPENDED, AuditAction.ORGANIZATION_ACTIVATED],
        )
        self.authenticate(self.abc_admin.user)
        self.assertEqual(self.client.get(organization_url(self.abc, "tickets/")).status_code, 200)

    def test_unknown_organization_gets_404(self):
        for method, suffix in (("get", ""), ("get", "members/"), ("post", "suspend/"), ("post", "activate/")):
            with self.subTest(suffix=suffix):
                response = getattr(self.client, method)(platform_url(f"organizations/999999/{suffix}"))
                self.assertEqual(response.status_code, 404)


class PlatformDashboardTests(PlatformTestCase):
    def test_dashboard_counts_from_the_database(self):
        starter = self.create_plan("starter")
        unused = self.create_plan("unused")
        self.subscribe(self.abc, starter, status=SubscriptionStatus.TRIAL)
        Organization.objects.filter(pk=self.xyz.pk).update(is_active=False)
        self.create_ticket()
        last_month = self.create_ticket()
        Ticket.objects.filter(pk=last_month.pk).update(created_at=month_start() - timedelta(seconds=1))
        self.as_platform_admin()
        self.client.post(platform_url(f"organizations/{self.xyz.pk}/activate/"))

        response = self.client.get(platform_url("dashboard/"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(
            data["organizations"], {"total": 2, "active": 2, "suspended": 0, "without_subscription": 1}
        )
        # Four members and the staff-only account; the Platform Admin isn't counted.
        self.assertEqual(data["users"], {"total": 5, "active": 5})
        self.assertEqual(data["tickets"], {"total": 2, "created_this_month": 1})
        self.assertEqual(
            data["subscriptions"], {"trial": 1, "active": 0, "past_due": 0, "cancelled": 0, "expired": 0}
        )
        self.assertEqual(
            data["plans"],
            [
                {"id": starter.pk, "name": "Starter", "code": "starter", "organizations": 1},
                {"id": unused.pk, "name": "Unused", "code": "unused", "organizations": 0},
            ],
        )
        self.assertEqual([entry["action"] for entry in data["recent_activity"]], [AuditAction.ORGANIZATION_ACTIVATED])
        self.assertEqual(parse_datetime(data["month_start"]), month_start())
