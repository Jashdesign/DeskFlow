"""Subscriptions: assignment, status changes, cancelling, renewing, expiry and the tenant's read-only view."""

from datetime import timedelta

from dateutil.relativedelta import relativedelta
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.organizations.models import Organization
from apps.organizations.tests.test_registration import registration_data
from apps.tickets.tests.helpers import organization_url

from .. import services
from ..models import AuditAction, BillingCycle, OrganizationSubscription, PlatformAuditLog, SubscriptionStatus
from .helpers import PlatformTestCase, platform_url


class SubscriptionTestCase(PlatformTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.starter = cls.create_plan("starter")
        cls.pro = cls.create_plan("pro")
        cls.legacy = cls.create_plan("legacy", is_active=False)

    def setUp(self):
        super().setUp()
        self.as_platform_admin()

    def assign(self, **data):
        data = {"organization": self.xyz.pk, "plan": self.starter.pk, "status": "ACTIVE", "billing_cycle": "NONE", **data}
        return self.client.post(platform_url("subscriptions/"), data, format="json")

    def change(self, subscription, **data):
        return self.client.patch(platform_url(f"subscriptions/{subscription.pk}/"), data, format="json")

    def cancel(self, subscription, at_period_end):
        return self.client.post(
            platform_url(f"subscriptions/{subscription.pk}/cancel/"), {"at_period_end": at_period_end}, format="json"
        )

    def renew(self, subscription):
        return self.client.post(platform_url(f"subscriptions/{subscription.pk}/renew/"))


class SubscriptionAssignmentTests(SubscriptionTestCase):
    def test_assign_a_trial(self):
        trial_end = timezone.now() + timedelta(days=14)

        response = self.assign(status="TRIAL", trial_ends_at=trial_end.isoformat())

        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual((data["status"], data["allows_changes"]), ("TRIAL", True))
        self.assertEqual(data["organization"]["slug"], self.xyz.slug)
        self.assertEqual(data["plan"]["code"], "starter")
        entry = PlatformAuditLog.objects.get()
        self.assertEqual(
            (entry.action, entry.actor, entry.organization, entry.target_id),
            (AuditAction.SUBSCRIPTION_ASSIGNED, self.platform_admin, self.xyz, data["id"]),
        )
        self.assertEqual((entry.new_values["plan"], entry.new_values["status"]), ("starter", "TRIAL"))

    def test_monthly_subscription_gets_its_first_billing_period(self):
        data = self.assign(billing_cycle="MONTHLY").json()

        start = parse_datetime(data["current_period_start"])
        self.assertEqual(parse_datetime(data["starts_at"]), start)
        self.assertEqual(parse_datetime(data["current_period_end"]), start + relativedelta(months=1))

    def test_invalid_assignments_create_nothing(self):
        self.subscribe(self.abc, self.starter)
        cases = {
            "trial without end": ({"status": "TRIAL"}, "trial_ends_at"),
            "inactive plan": ({"plan": self.legacy.pk}, "plan"),
            "already subscribed": ({"organization": self.abc.pk}, "organization"),
            "status not for new subscriptions": ({"status": "EXPIRED"}, "status"),
        }
        for name, (data, field) in cases.items():
            with self.subTest(name):
                response = self.assign(**data)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), [field])
        self.assertEqual(self.assign(plan=self.legacy.pk).json(), {"plan": [services.PLAN_NOT_OFFERED]})
        self.assertEqual(self.assign(organization=self.abc.pk).json(), {"organization": [services.ALREADY_SUBSCRIBED]})
        self.assertFalse(OrganizationSubscription.objects.filter(organization=self.xyz).exists())
        self.assertFalse(PlatformAuditLog.objects.exists())

    def test_registration_gives_new_organizations_the_default_plan(self):
        self.client.credentials()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post("/api/v1/organizations/register/", registration_data(), format="json")
        self.starter.is_default = True
        self.starter.save()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/api/v1/organizations/register/",
                registration_data(company_name="Beta Support", admin_email="owner@beta.com"),
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.content)
        # Registered before a default plan existed: no subscription, no limits.
        self.assertFalse(OrganizationSubscription.objects.filter(organization__name="Acme Support").exists())
        subscription = OrganizationSubscription.objects.get(organization__name="Beta Support")
        self.assertEqual(
            (subscription.plan, subscription.status, subscription.billing_cycle, subscription.current_period_end),
            (self.starter, SubscriptionStatus.ACTIVE, BillingCycle.NONE, None),
        )
        entry = PlatformAuditLog.objects.get()
        self.assertEqual((entry.action, entry.actor, entry.organization), (AuditAction.SUBSCRIPTION_ASSIGNED, None, subscription.organization))


class SubscriptionChangeTests(SubscriptionTestCase):
    def setUp(self):
        super().setUp()
        self.subscription = self.subscribe(self.abc, self.starter)

    def test_status_changes_follow_the_allowed_transitions(self):
        soon = (timezone.now() + timedelta(days=7)).isoformat()
        past = (timezone.now() - timedelta(minutes=1)).isoformat()

        self.assertEqual(list(self.change(self.subscription, status="PAST_DUE").json()), ["grace_period_ends_at"])
        self.assertEqual(
            list(self.change(self.subscription, status="PAST_DUE", grace_period_ends_at=past).json()),
            ["grace_period_ends_at"],
        )
        self.assertEqual(list(self.change(self.subscription, status="TRIAL").json()), ["status"])

        past_due = self.change(self.subscription, status="PAST_DUE", grace_period_ends_at=soon).json()
        self.assertEqual((past_due["status"], past_due["allows_changes"]), ("PAST_DUE", True))
        active = self.change(self.subscription, status="ACTIVE").json()
        self.assertEqual((active["status"], active["grace_period_ends_at"]), ("ACTIVE", None))
        expired = self.change(self.subscription, status="EXPIRED").json()
        self.assertEqual((expired["status"], expired["allows_changes"]), ("EXPIRED", False))
        self.assertIsNotNone(expired["ended_at"])
        self.assertEqual(list(self.change(self.subscription, status="ACTIVE").json()), ["status"])

        changes = PlatformAuditLog.objects.filter(action=AuditAction.SUBSCRIPTION_UPDATED).order_by("pk")
        self.assertEqual(
            [(entry.previous_values["status"], entry.new_values["status"]) for entry in changes],
            [("ACTIVE", "PAST_DUE"), ("PAST_DUE", "ACTIVE"), ("ACTIVE", "EXPIRED")],
        )

    def test_plan_changes_need_an_active_plan_and_unchanged_values_record_nothing(self):
        self.assertEqual(self.change(self.subscription).status_code, 200)
        self.assertEqual(self.change(self.subscription, plan=self.starter.pk).status_code, 200)
        self.assertFalse(PlatformAuditLog.objects.exists())

        self.assertEqual(self.change(self.subscription, plan=self.legacy.pk).json(), {"plan": [services.PLAN_NOT_OFFERED]})
        self.assertEqual(self.change(self.subscription, plan=self.pro.pk).json()["plan"]["code"], "pro")

        entry = PlatformAuditLog.objects.get()
        self.assertEqual((entry.previous_values, entry.new_values), ({"plan": "starter"}, {"plan": "pro"}))

    def test_cancelling_at_period_end_keeps_access_until_then(self):
        period_end = timezone.now() + timedelta(days=10)
        OrganizationSubscription.objects.filter(pk=self.subscription.pk).update(
            billing_cycle=BillingCycle.MONTHLY, current_period_start=period_end - relativedelta(months=1), current_period_end=period_end
        )

        data = self.cancel(self.subscription, at_period_end=True).json()

        self.assertEqual((data["status"], data["cancel_at_period_end"], data["allows_changes"]), ("CANCELLED", True, True))
        self.assertEqual(parse_datetime(data["ended_at"]), period_end)
        self.assertEqual(list(self.cancel(self.subscription, at_period_end=True).json()), ["at_period_end"])

        data = self.cancel(self.subscription, at_period_end=False).json()
        self.assertEqual((data["cancel_at_period_end"], data["allows_changes"]), (False, False))
        self.assertEqual(
            self.cancel(self.subscription, at_period_end=False).json(), {"non_field_errors": [services.SUBSCRIPTION_ENDED]}
        )
        self.assertEqual(
            PlatformAuditLog.objects.filter(action=AuditAction.SUBSCRIPTION_CANCELLED).count(), 2
        )

    def test_cancelling_at_period_end_needs_a_running_period(self):
        response = self.cancel(self.subscription, at_period_end=True)

        self.assertEqual(list(response.json()), ["at_period_end"])
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, SubscriptionStatus.ACTIVE)

    def test_renewing_extends_a_running_period(self):
        period_end = timezone.now() + timedelta(days=10)
        period_start = period_end - relativedelta(months=1)
        OrganizationSubscription.objects.filter(pk=self.subscription.pk).update(
            billing_cycle=BillingCycle.MONTHLY, current_period_start=period_start, current_period_end=period_end
        )
        self.cancel(self.subscription, at_period_end=True)

        data = self.renew(self.subscription).json()

        self.assertEqual((data["status"], data["cancel_at_period_end"], data["ended_at"]), ("ACTIVE", False, None))
        # Today stays inside the current period.
        self.assertEqual(parse_datetime(data["current_period_start"]), period_start)
        self.assertEqual(parse_datetime(data["current_period_end"]), period_end + relativedelta(months=1))
        self.assertEqual(PlatformAuditLog.objects.last().action, AuditAction.SUBSCRIPTION_RENEWED)

    def test_renewing_an_ended_subscription_needs_an_active_plan(self):
        self.change(self.subscription, status="EXPIRED")
        self.starter.is_active = False
        self.starter.save()

        self.assertEqual(self.renew(self.subscription).json(), {"plan": [services.PLAN_NOT_OFFERED]})

        self.starter.is_active = True
        self.starter.save()
        data = self.renew(self.subscription).json()
        self.assertEqual((data["status"], data["allows_changes"], data["current_period_end"]), ("ACTIVE", True, None))

    def test_an_unbilled_active_subscription_has_nothing_to_renew(self):
        response = self.renew(self.subscription)

        self.assertEqual(list(response.json()), ["billing_cycle"])
        self.assertFalse(PlatformAuditLog.objects.exists())


class SubscriptionListTests(SubscriptionTestCase):
    def test_lapsed_trials_and_grace_periods_are_shown_as_expired(self):
        now = timezone.now()
        trial = self.subscribe(self.abc, self.starter, status=SubscriptionStatus.TRIAL, starts_at=now - timedelta(days=20), trial_ends_at=now - timedelta(days=6))
        past_due = self.subscribe(self.xyz, self.pro, status=SubscriptionStatus.PAST_DUE, grace_period_ends_at=now - timedelta(hours=1))

        results = self.client.get(platform_url("subscriptions/")).json()["results"]

        self.assertEqual([(row["status"], row["allows_changes"]) for row in results], [("EXPIRED", False), ("EXPIRED", False)])
        trial.refresh_from_db()
        past_due.refresh_from_db()
        self.assertEqual(trial.ended_at, trial.trial_ends_at)
        self.assertEqual(past_due.ended_at, past_due.grace_period_ends_at)
        # Automatic expiry isn't a Platform Admin's action, so it isn't audited.
        self.assertFalse(PlatformAuditLog.objects.exists())

    def test_filters_and_search(self):
        self.subscribe(self.abc, self.starter, status=SubscriptionStatus.TRIAL)
        self.subscribe(self.xyz, self.pro, billing_cycle=BillingCycle.YEARLY, current_period_start=timezone.now(), current_period_end=timezone.now() + relativedelta(years=1))

        def organizations(**params):
            return [row["organization"]["name"] for row in self.client.get(platform_url("subscriptions/"), params).json()["results"]]

        self.assertEqual(organizations(), ["ABC Technologies", "XYZ Solutions"])
        self.assertEqual(organizations(status="TRIAL"), ["ABC Technologies"])
        self.assertEqual(organizations(plan=self.pro.pk), ["XYZ Solutions"])
        self.assertEqual(organizations(billing_cycle="YEARLY"), ["XYZ Solutions"])
        self.assertEqual(organizations(search="xyz"), ["XYZ Solutions"])
        self.assertEqual(self.client.get(platform_url("subscriptions/"), {"status": "LOST"}).status_code, 400)


class TenantPlanViewTests(PlatformTestCase):
    def test_company_admins_see_their_plan_read_only(self):
        plan = self.create_plan("starter", max_staff_members=5, monthly_price="19.00", currency="USD")
        self.subscribe(self.abc, plan)
        url = organization_url(self.abc, "subscription/")
        self.authenticate(self.abc_admin.user)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["status"], data["allows_changes"]), ("ACTIVE", True))
        self.assertEqual((data["plan"]["code"], data["plan"]["max_staff_members"], data["plan"]["monthly_price"]), ("starter", 5, "19.00"))
        for method in (self.client.post, self.client.patch, self.client.put, self.client.delete):
            self.assertEqual(method(url, {"status": "ACTIVE"}, format="json").status_code, 405)

    def test_only_company_admins_of_the_organization_see_it(self):
        self.subscribe(self.abc, self.create_plan("starter"))
        for membership in (self.abc_agent, self.abc_customer, self.xyz_admin):
            with self.subTest(email=membership.user.email):
                self.authenticate(membership.user)
                self.assertEqual(self.client.get(organization_url(self.abc, "subscription/")).status_code, 403)
                self.assertEqual(self.client.get(organization_url(self.abc, "usage/")).status_code, 403)

    def test_organizations_without_a_subscription_have_no_limits(self):
        self.authenticate(self.xyz_admin.user)

        self.assertEqual(self.client.get(organization_url(self.xyz, "subscription/")).status_code, 404)
        usage = self.client.get(organization_url(self.xyz, "usage/")).json()
        self.assertEqual((usage["has_subscription"], usage["allows_changes"]), (False, True))
        self.assertEqual(usage["staff_members"], {"used": 1, "pending_invitations": 0, "limit": None})
        self.assertEqual(usage["features"], {"attachments": True, "automation": True, "sla": True})

    def test_suspended_organizations_are_not_found(self):
        self.subscribe(self.abc, self.create_plan("starter"))
        Organization.objects.filter(pk=self.abc.pk).update(is_active=False)
        self.authenticate(self.abc_admin.user)

        self.assertEqual(self.client.get(organization_url(self.abc, "subscription/")).status_code, 404)
