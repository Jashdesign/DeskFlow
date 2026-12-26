"""Plan management: validation, the single default plan, audit entries and deletion rules."""

from django.db import IntegrityError, transaction

from .. import services
from ..models import AuditAction, Plan, PlatformAuditLog
from ..serializers import PLAN_CODE_TAKEN
from .helpers import PlatformTestCase, platform_url

STARTER = {
    "name": "Starter",
    "code": "Starter",
    "monthly_price": "19.00",
    "currency": "usd",
    "max_staff_members": 3,
    "max_monthly_tickets": 100,
    "max_storage_bytes": 1048576,
}


class PlanTests(PlatformTestCase):
    def setUp(self):
        super().setUp()
        self.as_platform_admin()

    def create(self, **data):
        return self.client.post(platform_url("plans/"), data, format="json")

    def update(self, plan, **data):
        return self.client.patch(platform_url(f"plans/{plan.pk}/"), data, format="json")

    def actions(self):
        return list(PlatformAuditLog.objects.order_by("pk").values_list("action", flat=True))

    def test_create_normalises_code_and_currency_and_records_the_plan(self):
        response = self.create(**STARTER)

        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual((data["code"], data["currency"], data["monthly_price"]), ("starter", "USD", "19.00"))
        self.assertEqual((data["annual_price"], data["subscription_count"]), (None, 0))
        self.assertEqual((data["is_active"], data["is_default"]), (True, False))
        self.assertEqual(
            (data["attachments_enabled"], data["automation_enabled"], data["sla_enabled"]), (True, True, True)
        )
        entry = PlatformAuditLog.objects.get()
        self.assertEqual((entry.action, entry.actor, entry.target_id), (AuditAction.PLAN_CREATED, self.platform_admin, data["id"]))
        self.assertEqual(entry.new_values["code"], "starter")
        self.assertEqual(entry.new_values["monthly_price"], "19.00")

    def test_invalid_plans_are_refused(self):
        self.create_plan("starter")
        cases = {
            "duplicate code in other case": ({"code": "STARTER"}, {"code": [PLAN_CODE_TAKEN]}),
            "code with spaces": ({"code": "my plan"}, "code"),
            "price without currency": ({"code": "pro", "currency": ""}, {"currency": ["Set the currency of the prices."]}),
            "malformed currency": ({"code": "pro", "currency": "U5D"}, "currency"),
            "negative price": ({"code": "pro", "monthly_price": "-1.00"}, "monthly_price"),
            "no staff at all": ({"code": "pro", "max_staff_members": 0}, "max_staff_members"),
        }
        for name, (changes, expected) in cases.items():
            with self.subTest(name):
                response = self.create(**{**STARTER, **changes})
                self.assertEqual(response.status_code, 400)
                if isinstance(expected, dict):
                    self.assertEqual(response.json(), expected)
                else:
                    self.assertEqual(list(response.json()), [expected])
        self.assertEqual(Plan.objects.count(), 1)
        self.assertFalse(PlatformAuditLog.objects.exists())

    def test_one_default_plan_moves_between_plans(self):
        first = self.create(**{**STARTER, "is_default": True}).json()
        second = self.create_plan("pro")

        self.assertEqual(self.update(second, is_default=True).status_code, 200)

        self.assertEqual(list(Plan.objects.filter(is_default=True)), [second])
        changes = PlatformAuditLog.objects.filter(action=AuditAction.DEFAULT_PLAN_CHANGED).order_by("pk")
        self.assertEqual(
            [(entry.target_id, entry.previous_values, entry.new_values) for entry in changes],
            [
                (first["id"], {"default_plan": None}, {"default_plan": "starter"}),
                (second.pk, {"default_plan": "starter"}, {"default_plan": "pro"}),
            ],
        )

    def test_default_plan_must_stay_active(self):
        default = self.create_plan("starter", is_default=True)
        inactive = self.create_plan("legacy", is_active=False)

        response = self.update(inactive, is_default=True)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"is_default": [services.DEFAULT_PLAN_INACTIVE]})
        for response in (
            self.update(default, is_active=False),
            self.client.post(platform_url(f"plans/{default.pk}/deactivate/")),
        ):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), {"is_active": [services.DEFAULT_PLAN_PROTECTED]})

        # Clearing the default first makes deactivation possible.
        self.assertEqual(self.update(default, is_default=False).status_code, 200)
        self.assertEqual(self.client.post(platform_url(f"plans/{default.pk}/deactivate/")).status_code, 200)
        self.assertEqual(self.actions(), [AuditAction.DEFAULT_PLAN_CHANGED, AuditAction.PLAN_DEACTIVATED])
        self.assertEqual(PlatformAuditLog.objects.first().new_values, {"default_plan": None})

    def test_update_records_only_what_changed(self):
        plan = self.create_plan("starter", max_monthly_tickets=100)

        response = self.update(plan, max_monthly_tickets=50, code="renamed", description="For small teams")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "starter")
        entry = PlatformAuditLog.objects.get()
        self.assertEqual(entry.action, AuditAction.PLAN_UPDATED)
        self.assertEqual(entry.previous_values, {"description": "", "max_monthly_tickets": 100})
        self.assertEqual(entry.new_values, {"description": "For small teams", "max_monthly_tickets": 50})

        self.update(plan, max_monthly_tickets=50)
        self.assertEqual(PlatformAuditLog.objects.count(), 1)

    def test_deactivate_and_reactivate(self):
        plan = self.create_plan("starter")
        url = platform_url(f"plans/{plan.pk}/deactivate/")

        self.assertFalse(self.client.post(url).json()["is_active"])
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertTrue(self.update(plan, is_active=True).json()["is_active"])

        self.assertEqual(self.actions(), [AuditAction.PLAN_DEACTIVATED, AuditAction.PLAN_ACTIVATED])

    def test_only_unused_plans_that_are_not_the_default_can_be_deleted(self):
        in_use = self.create_plan("starter")
        self.subscribe(self.abc, in_use)
        default = self.create_plan("free", is_default=True)
        unused = self.create_plan("legacy")

        for plan, message in ((in_use, services.PLAN_IN_USE), (default, services.DEFAULT_PLAN_PROTECTED)):
            with self.subTest(plan=plan.code):
                response = self.client.delete(platform_url(f"plans/{plan.pk}/"))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"non_field_errors": [message]})

        self.assertEqual(self.client.delete(platform_url(f"plans/{unused.pk}/")).status_code, 204)
        self.assertEqual(set(Plan.objects.values_list("code", flat=True)), {"starter", "free"})
        entry = PlatformAuditLog.objects.get()
        self.assertEqual((entry.action, entry.target_id), (AuditAction.PLAN_DELETED, unused.pk))
        self.assertEqual(entry.previous_values["code"], "legacy")

    def test_list_puts_the_default_first_and_counts_subscriptions(self):
        legacy = self.create_plan("legacy", is_active=False)
        pro = self.create_plan("pro")
        free = self.create_plan("free", is_default=True)
        self.subscribe(self.abc, pro)
        self.subscribe(self.xyz, pro)

        results = self.client.get(platform_url("plans/")).json()["results"]

        self.assertEqual([plan["id"] for plan in results], [free.pk, pro.pk, legacy.pk])
        self.assertEqual([plan["subscription_count"] for plan in results], [0, 2, 0])

    def test_database_keeps_one_active_default_plan(self):
        self.create_plan("free", is_default=True)

        for fields in ({"code": "pro", "is_default": True}, {"code": "legacy", "is_default": True, "is_active": False}):
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), transaction.atomic():
                Plan.objects.create(name="Other", **fields)
