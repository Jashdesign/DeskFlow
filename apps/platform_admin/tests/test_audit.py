"""The platform audit log: append-only entries and the filtered, newest-first list."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.organizations.tests.helpers import PASSWORD

from .. import services
from ..models import AuditAction, PlatformAuditLog
from .helpers import PlatformTestCase, platform_url

User = get_user_model()


class AuditLogTests(PlatformTestCase):
    def setUp(self):
        super().setUp()
        self.second_admin = User.objects.create_superuser(email="ops@deskflow.test", password=PASSWORD)
        self.as_platform_admin()

    def entries(self, **params):
        response = self.client.get(platform_url("audit-logs/"), params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_entries_cannot_be_changed_or_deleted(self):
        entry = services.record(actor=self.platform_admin, action=AuditAction.ORGANIZATION_SUSPENDED, target=self.abc)

        entry.new_values = {"is_active": True}
        with self.assertRaises(ValueError):
            entry.save()
        with self.assertRaises(ValueError):
            entry.delete()
        self.assertEqual(PlatformAuditLog.objects.get().new_values, {})
        for method in (self.client.patch, self.client.put, self.client.delete):
            self.assertEqual(method(platform_url(f"audit-logs/{entry.pk}/")).status_code, 404)

    def test_list_is_newest_first_and_filterable(self):
        self.client.post(platform_url(f"organizations/{self.xyz.pk}/suspend/"))
        self.authenticate(self.second_admin)
        plan = self.client.post(platform_url("plans/"), {"name": "Starter", "code": "starter"}, format="json").json()
        self.client.post(platform_url(f"organizations/{self.xyz.pk}/activate/"))

        data = self.entries()

        self.assertEqual(
            [entry["action"] for entry in data["results"]],
            [AuditAction.ORGANIZATION_ACTIVATED, AuditAction.PLAN_CREATED, AuditAction.ORGANIZATION_SUSPENDED],
        )
        newest = data["results"][0]
        self.assertEqual(newest["actor"], {"id": self.second_admin.pk, "email": "ops@deskflow.test", "first_name": "", "last_name": ""})
        self.assertEqual(newest["organization"], {"id": self.xyz.pk, "name": "XYZ Solutions", "slug": self.xyz.slug, "is_active": True})
        self.assertEqual((newest["target_type"], newest["target_id"]), ("ORGANIZATION", self.xyz.pk))

        def actions(**params):
            return [entry["action"] for entry in self.entries(**params)["results"]]

        self.assertEqual(actions(action="PLAN_CREATED"), ["PLAN_CREATED"])
        self.assertEqual(len(actions(organization=self.xyz.pk)), 2)
        self.assertEqual(actions(actor=self.platform_admin.pk), ["ORGANIZATION_SUSPENDED"])
        self.assertEqual(self.entries(action="PLAN_CREATED")["results"][0]["target_id"], plan["id"])
        later = (timezone.now() + timedelta(minutes=1)).isoformat()
        earlier = (timezone.now() - timedelta(minutes=1)).isoformat()
        self.assertEqual(len(actions(created_after=earlier, created_before=later)), 3)
        self.assertEqual(actions(created_after=later), [])

        for params in ({"action": "PASSWORD_CHANGED"}, {"created_after": later, "created_before": earlier}, {"actor": "x"}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(platform_url("audit-logs/"), params).status_code, 400)

    def test_entries_outlive_the_records_and_admins_they_mention(self):
        plan = self.create_plan("legacy")
        self.authenticate(self.second_admin)
        self.client.post(platform_url(f"plans/{plan.pk}/deactivate/"))
        self.client.delete(platform_url(f"plans/{plan.pk}/"))
        self.as_platform_admin()
        self.second_admin.delete()

        deleted, deactivated = self.entries()["results"]

        self.assertEqual((deleted["action"], deleted["target_id"], deleted["actor"]), ("PLAN_DELETED", plan.pk, None))
        self.assertEqual(deleted["previous_values"]["code"], "legacy")
        # The plan is gone, but every entry about it still names it.
        self.assertEqual((deleted["target_name"], deactivated["target_name"]), ("Legacy", "Legacy"))

    def test_plan_entries_name_the_plan_even_when_the_name_is_unchanged(self):
        plan = self.create_plan("starter")
        self.client.patch(platform_url(f"plans/{plan.pk}/"), {"max_staff_members": 9}, format="json")
        self.client.post(platform_url(f"organizations/{self.xyz.pk}/suspend/"))

        organization_entry, plan_entry = self.entries()["results"]

        self.assertEqual((plan_entry["action"], plan_entry["target_name"]), ("PLAN_UPDATED", "Starter"))
        self.assertNotIn("name", plan_entry["new_values"])
        self.assertIsNone(organization_entry["target_name"])
