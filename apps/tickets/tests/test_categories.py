from apps.organizations.models import MembershipRole

from ..models import Category
from .helpers import TicketTestCase, organization_url, public_url


def categories_url(organization, suffix=""):
    return organization_url(organization, f"categories/{suffix}")


class CategoryManagementTests(TicketTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.billing = Category.objects.create(organization=cls.abc, name="Billing")
        cls.retired = Category.objects.create(organization=cls.abc, name="Retired", is_active=False)
        cls.xyz_billing = Category.objects.create(organization=cls.xyz, name="Shipping")

    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_admin.user)

    def create(self, name, organization=None):
        return self.client.post(categories_url(organization or self.abc), {"name": name}, format="json")

    def test_staff_list_includes_inactive_categories_of_their_organisation_only(self):
        for member in (self.abc_admin, self.abc_agent):
            with self.subTest(role=member.role):
                self.authenticate(member.user)
                response = self.client.get(categories_url(self.abc))

                self.assertEqual(response.status_code, 200)
                results = response.json()["results"]
                self.assertEqual([c["name"] for c in results], ["Billing", "Retired"])
                self.assertEqual(set(results[0]), {"id", "name", "is_active", "created_at", "updated_at"})

    def test_admin_creates_a_trimmed_category(self):
        response = self.create("  Technical    support ")

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["name"], "Technical support")
        self.assertTrue(response.json()["is_active"])
        category = Category.objects.get(pk=response.json()["id"])
        self.assertEqual((category.organization, category.name), (self.abc, "Technical support"))

    def test_names_are_unique_per_organisation_ignoring_case(self):
        self.assertEqual(self.create(" BILLING ").json(), {"name": ["A category with this name already exists."]})
        # XYZ may use the same name...
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.create("Billing", organization=self.xyz).status_code, 201)
        # ...and renaming into a taken name is refused too.
        self.authenticate(self.abc_admin.user)
        response = self.client.patch(categories_url(self.abc, f"{self.retired.pk}/"), {"name": "billing"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Category.objects.filter(organization=self.abc).count(), 2)

    def test_blank_and_overlong_names_are_rejected(self):
        for name in ("", "   ", "x" * 101):
            with self.subTest(name=name):
                response = self.create(name)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), ["name"])

    def test_admin_renames_and_deactivates_a_category(self):
        url = categories_url(self.abc, f"{self.billing.pk}/")

        response = self.client.patch(url, {"name": "Payments", "is_active": False}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.billing.refresh_from_db()
        self.assertEqual((self.billing.name, self.billing.is_active), ("Payments", False))
        # Keeping its own name (in another case) is not a conflict.
        self.assertEqual(self.client.patch(url, {"name": "PAYMENTS"}, format="json").status_code, 200)
        # Only PATCH is offered for changes.
        self.assertEqual(self.client.put(url, {"name": "X", "is_active": True}, format="json").status_code, 405)

    def test_unused_category_is_deleted_but_one_used_by_a_ticket_is_kept(self):
        self.create_ticket(category=self.billing)

        response = self.client.delete(categories_url(self.abc, f"{self.billing.pk}/"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"non_field_errors": ["This category is used by tickets and can't be deleted. Deactivate it instead."]},
        )
        self.assertTrue(Category.objects.filter(pk=self.billing.pk).exists())

        self.assertEqual(self.client.delete(categories_url(self.abc, f"{self.retired.pk}/")).status_code, 204)
        self.assertFalse(Category.objects.filter(pk=self.retired.pk).exists())

    def test_only_admins_change_categories(self):
        for member in (self.abc_agent, self.abc_customer):
            with self.subTest(role=member.role):
                self.authenticate(member.user)
                url = categories_url(self.abc, f"{self.billing.pk}/")

                self.assertEqual(self.create("New").status_code, 403)
                self.assertEqual(self.client.patch(url, {"name": "Hacked"}, format="json").status_code, 403)
                self.assertEqual(self.client.delete(url).status_code, 403)

        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.client.get(categories_url(self.abc)).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(categories_url(self.abc)).status_code, 401)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.name, "Billing")
        self.assertFalse(Category.objects.filter(name="New").exists())

    def test_categories_of_another_organisation_cannot_be_reached(self):
        url = categories_url(self.abc, f"{self.xyz_billing.pk}/")

        self.assertEqual(self.client.patch(url, {"name": "Mine now"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        # An ABC admin has no rights in XYZ, whatever the URL says.
        self.assertEqual(self.create("Sneaky", organization=self.xyz).status_code, 403)
        self.assertEqual(self.client.get(categories_url(self.xyz)).status_code, 403)
        # The organisation always comes from the URL, never from the body.
        response = self.client.post(categories_url(self.abc), {"name": "Mine", "organization": self.xyz.pk}, format="json")
        self.assertEqual(Category.objects.get(pk=response.json()["id"]).organization, self.abc)
        self.xyz_billing.refresh_from_db()
        self.assertEqual(self.xyz_billing.name, "Shipping")

    def test_deactivated_admin_loses_access(self):
        second_admin = self.add_member(self.abc, "second@abc.com", MembershipRole.ADMIN, is_active=False)
        self.authenticate(second_admin.user)

        self.assertEqual(self.client.get(categories_url(self.abc)).status_code, 403)
        self.assertEqual(self.create("New").status_code, 403)


class PublicCategoryTests(TicketTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Category.objects.create(organization=cls.abc, name="Technical")
        Category.objects.create(organization=cls.abc, name="Billing")
        Category.objects.create(organization=cls.abc, name="Retired", is_active=False)
        Category.objects.create(organization=cls.xyz, name="XYZ only")

    def test_lists_active_categories_of_the_organisation_without_authentication(self):
        response = self.client.get(public_url(self.abc, "categories/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([category["name"] for category in response.json()], ["Billing", "Technical"])
        self.assertEqual(set(response.json()[0]), {"id", "name"})

    def test_ignores_a_stale_token_and_hides_inactive_organisations(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-valid-token")
        self.assertEqual(self.client.get(public_url(self.abc, "categories/")).status_code, 200)

        self.abc.is_active = False
        self.abc.save()
        response = self.client.get(public_url(self.abc, "categories/"))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Organization not found."})
