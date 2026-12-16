from apps.organizations.models import MembershipRole
from apps.tickets.models import Category

from ..models import CategoryAssignmentRule, OrganizationAutomationSettings
from ..serializers import RULE_EXISTS
from .helpers import AutomationTestCase

DEFAULT_SETTINGS = {
    "is_enabled": True,
    "category_auto_assignment_enabled": True,
    "sla_enabled": True,
    "first_response_sla_minutes": 24 * 60,
    "resolution_sla_minutes": 5 * 24 * 60,
    "sla_escalation_enabled": True,
    "customer_reminders_enabled": True,
    "customer_waiting_reminder_minutes": 2 * 24 * 60,
    "auto_close_enabled": False,
    "auto_close_resolved_after_days": 7,
}
NOT_AN_EMPLOYEE = "Select an active Company Admin or Support Agent of this organization."
NOT_A_CATEGORY = "Select an active category of this organization."
AT_LEAST = "Ensure this value is greater than or equal to {}."
AT_MOST = "Ensure this value is less than or equal to {}."
NOT_AN_INTEGER = "A valid integer is required."
SHORTER_THAN_FIRST_RESPONSE = "Can't be shorter than the first-response target."


def without_timestamps(data):
    return {key: value for key, value in data.items() if key not in ("created_at", "updated_at")}


class AutomationSettingsAPITests(AutomationTestCase):
    def setUp(self):
        super().setUp()
        self.url = self.automation_url("settings/")

    def test_defaults_are_returned_and_stored_on_first_use(self):
        response = self.request("get", self.abc_admin, self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(without_timestamps(response.json()), DEFAULT_SETTINGS)
        stored = OrganizationAutomationSettings.objects.values_list("organization", flat=True)
        self.assertEqual(list(stored), [self.abc.pk])

    def test_admins_change_only_their_own_organisations_settings(self):
        changes = {
            "auto_close_enabled": True,
            "auto_close_resolved_after_days": 3,
            "first_response_sla_minutes": 60,
        }

        response = self.request("patch", self.abc_admin, self.url, {**changes, "organization": self.xyz.pk})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(without_timestamps(response.json()), {**DEFAULT_SETTINGS, **changes})
        xyz_settings = self.request("get", self.xyz_admin, self.automation_url("settings/", self.xyz)).json()
        self.assertEqual(without_timestamps(xyz_settings), DEFAULT_SETTINGS)

    def test_out_of_range_and_inconsistent_values_are_rejected(self):
        cases = [
            ({"first_response_sla_minutes": 14}, "first_response_sla_minutes", AT_LEAST.format(15)),
            ({"first_response_sla_minutes": 0}, "first_response_sla_minutes", AT_LEAST.format(15)),
            ({"first_response_sla_minutes": -60}, "first_response_sla_minutes", AT_LEAST.format(15)),
            ({"resolution_sla_minutes": 90 * 24 * 60 + 1}, "resolution_sla_minutes", AT_MOST.format(129600)),
            ({"customer_waiting_reminder_minutes": 59}, "customer_waiting_reminder_minutes", AT_LEAST.format(60)),
            ({"auto_close_resolved_after_days": 0}, "auto_close_resolved_after_days", AT_LEAST.format(1)),
            ({"auto_close_resolved_after_days": 91}, "auto_close_resolved_after_days", AT_MOST.format(90)),
            ({"auto_close_resolved_after_days": "soon"}, "auto_close_resolved_after_days", NOT_AN_INTEGER),
            ({"auto_close_resolved_after_days": 2.5}, "auto_close_resolved_after_days", NOT_AN_INTEGER),
            ({"auto_close_enabled": "maybe"}, "auto_close_enabled", "Must be a valid boolean."),
            ({"resolution_sla_minutes": 60}, "resolution_sla_minutes", SHORTER_THAN_FIRST_RESPONSE),
            (
                {"first_response_sla_minutes": 120, "resolution_sla_minutes": 90},
                "resolution_sla_minutes",
                SHORTER_THAN_FIRST_RESPONSE,
            ),
        ]
        for data, field, message in cases:
            with self.subTest(data=data):
                response = self.request("patch", self.abc_admin, self.url, data)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {field: [message]})

        self.assertEqual(without_timestamps(self.request("get", self.abc_admin, self.url).json()), DEFAULT_SETTINGS)


class AutomationAccessTests(AutomationTestCase):
    def test_only_the_organisations_active_admins_can_use_automation(self):
        former_admin = self.add_member(self.abc, "former@abc.com", MembershipRole.ADMIN, is_active=False)
        rule = CategoryAssignmentRule.objects.create(
            organization=self.abc, category=self.billing, assignee=self.abc_agent
        )
        new_rule = {"category": self.billing.pk, "assignee": self.abc_agent.pk}
        requests = [
            ("get", self.automation_url("settings/"), None),
            ("patch", self.automation_url("settings/"), {"auto_close_enabled": True}),
            ("get", self.automation_url("assignment-rules/"), None),
            ("post", self.automation_url("assignment-rules/"), new_rule),
            ("patch", self.automation_url(f"assignment-rules/{rule.pk}/"), {"is_active": False}),
            ("delete", self.automation_url(f"assignment-rules/{rule.pk}/"), None),
        ]
        for method, url, data in requests:
            for membership in (self.abc_agent, self.abc_customer, self.xyz_admin, former_admin):
                with self.subTest(method=method, url=url, member=membership.user.email):
                    self.assertEqual(self.request(method, membership, url, data).status_code, 403)
            with self.subTest(method=method, url=url, member=None):
                self.client.credentials()
                self.assertEqual(getattr(self.client, method)(url, data, format="json").status_code, 401)

        self.assertFalse(OrganizationAutomationSettings.objects.filter(auto_close_enabled=True).exists())
        self.assertEqual(list(CategoryAssignmentRule.objects.values_list("is_active", flat=True)), [True])


class AssignmentRuleAPITests(AutomationTestCase):
    def setUp(self):
        super().setUp()
        self.url = self.automation_url("assignment-rules/")

    def rule_url(self, rule_id):
        return f"{self.url}{rule_id}/"

    def test_admins_create_list_change_and_delete_rules(self):
        data = {"category": self.billing.pk, "assignee": self.abc_agent.pk}
        response = self.request("post", self.abc_admin, self.url, data)

        self.assertEqual(response.status_code, 201, response.content)
        rule = CategoryAssignmentRule.objects.get()
        self.assertEqual(
            without_timestamps(response.json()),
            {
                "id": rule.pk,
                "category": {"id": self.billing.pk, "name": "Billing"},
                "assignee": {
                    "id": self.abc_agent.pk,
                    "email": "agent@abc.com",
                    "first_name": "Bob",
                    "last_name": "Agent",
                },
                "is_active": True,
            },
        )
        self.assertEqual(rule.organization, self.abc)

        listed = self.request("get", self.abc_admin, self.url).json()
        self.assertEqual([item["id"] for item in listed["results"]], [rule.pk])

        response = self.request("patch", self.abc_admin, self.rule_url(rule.pk), {"assignee": self.abc_admin2.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["assignee"]["id"], self.abc_admin2.pk)

        response = self.request("put", self.abc_admin, self.rule_url(rule.pk), {**data, "is_active": False})
        self.assertEqual(response.status_code, 405)

        self.assertEqual(self.request("delete", self.abc_admin, self.rule_url(rule.pk)).status_code, 204)
        self.assertFalse(CategoryAssignmentRule.objects.exists())

    def test_category_and_assignee_must_be_active_and_of_this_organisation(self):
        xyz_category = Category.objects.create(organization=self.xyz, name="Billing")
        archived = Category.objects.create(organization=self.abc, name="Old", is_active=False)
        former_agent = self.add_member(self.abc, "former@abc.com", MembershipRole.AGENT, is_active=False)
        locked_agent = self.add_member(self.abc, "locked@abc.com", MembershipRole.AGENT)
        locked_agent.user.is_active = False
        locked_agent.user.save()
        cases = [
            ({"category": xyz_category.pk}, {"category": [NOT_A_CATEGORY]}),
            ({"category": archived.pk}, {"category": [NOT_A_CATEGORY]}),
            ({"category": 999999}, {"category": [NOT_A_CATEGORY]}),
            ({"assignee": self.xyz_admin.pk}, {"assignee": [NOT_AN_EMPLOYEE]}),
            ({"assignee": self.abc_customer.pk}, {"assignee": [NOT_AN_EMPLOYEE]}),
            ({"assignee": former_agent.pk}, {"assignee": [NOT_AN_EMPLOYEE]}),
            ({"assignee": locked_agent.pk}, {"assignee": [NOT_AN_EMPLOYEE]}),
            ({"category": None}, {"category": ["This field may not be null."]}),
            ({"assignee": "Bob"}, {"assignee": ["Incorrect type. Expected pk value, received str."]}),
        ]
        valid = {"category": self.billing.pk, "assignee": self.abc_agent.pk}
        for data, errors in cases:
            with self.subTest(data=data):
                response = self.request("post", self.abc_admin, self.url, {**valid, **data})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), errors)

        response = self.request("post", self.abc_admin, self.url, {})
        required = ["This field is required."]
        self.assertEqual(response.json(), {"category": required, "assignee": required})
        self.assertFalse(CategoryAssignmentRule.objects.exists())

        # The same checks apply when changing a rule.
        rule = CategoryAssignmentRule.objects.create(
            organization=self.abc, category=self.billing, assignee=self.abc_agent
        )
        response = self.request("patch", self.abc_admin, self.rule_url(rule.pk), {"assignee": self.xyz_admin.pk})
        self.assertEqual(response.json(), {"assignee": [NOT_AN_EMPLOYEE]})

    def test_a_category_has_at_most_one_active_rule(self):
        data = {"category": self.billing.pk, "assignee": self.abc_agent.pk}
        first = self.request("post", self.abc_admin, self.url, data).json()["id"]

        response = self.request("post", self.abc_admin, self.url, {**data, "assignee": self.abc_admin2.pk})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"category": [RULE_EXISTS]})

        # An inactive rule can wait in reserve, but can't be switched on next to the active one.
        spare = self.request("post", self.abc_admin, self.url, {**data, "is_active": False}).json()["id"]
        response = self.request("patch", self.abc_admin, self.rule_url(spare), {"is_active": True})
        self.assertEqual(response.json(), {"category": [RULE_EXISTS]})

        self.request("patch", self.abc_admin, self.rule_url(first), {"is_active": False})
        response = self.request("patch", self.abc_admin, self.rule_url(spare), {"is_active": True})
        self.assertEqual(response.status_code, 200, response.content)
        active_rules = CategoryAssignmentRule.objects.filter(is_active=True).values_list("pk", flat=True)
        self.assertEqual(list(active_rules), [spare])

    def test_other_organisations_rules_are_invisible(self):
        xyz_category = Category.objects.create(organization=self.xyz, name="Billing")
        xyz_rule = CategoryAssignmentRule.objects.create(
            organization=self.xyz, category=xyz_category, assignee=self.xyz_admin
        )

        self.assertEqual(self.request("get", self.abc_admin, self.url).json()["results"], [])
        for method, data in (("patch", {"is_active": False}), ("delete", None)):
            with self.subTest(method=method):
                response = self.request(method, self.abc_admin, self.rule_url(xyz_rule.pk), data)
                self.assertEqual(response.status_code, 404)
        self.assertEqual(self.request("patch", self.abc_admin, self.rule_url(999999), {}).status_code, 404)

        xyz_rule.refresh_from_db()
        self.assertTrue(xyz_rule.is_active)
