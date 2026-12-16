from ..models import Membership, MembershipRole
from ..services import LAST_ACTIVE_ADMIN
from .helpers import TenantAPITestCase


def members_url(organization, suffix=""):
    return f"/api/v1/organizations/{organization.slug}/members/{suffix}"


class EmployeeManagementTests(TenantAPITestCase):
    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_admin.user)

    def list_emails(self, query=""):
        response = self.client.get(members_url(self.abc) + query)
        self.assertEqual(response.status_code, 200, response.content)
        return [employee["email"] for employee in response.json()["results"]]

    def change_role(self, membership, role, organization=None):
        return self.client.patch(
            members_url(organization or self.abc, f"{membership.pk}/role/"), {"role": role}, format="json"
        )

    def deactivate(self, membership, organization=None):
        return self.client.post(members_url(organization or self.abc, f"{membership.pk}/deactivate/"))

    def test_admin_lists_employees_without_customers(self):
        # Organisation, user (JWT), membership, count and one page: no query per employee.
        with self.assertNumQueries(5):
            response = self.client.get(members_url(self.abc))

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body["count"], body["next"], body["previous"]), (2, None, None))
        self.assertEqual([e["email"] for e in body["results"]], ["admin@abc.com", "agent@abc.com"])
        self.assertEqual(
            set(body["results"][1]),
            {"id", "email", "first_name", "last_name", "role", "is_active", "created_at", "updated_at"},
        )

    def test_employees_can_be_searched_and_filtered(self):
        self.add_member(self.abc, "dave@abc.com", MembershipRole.AGENT, "Dave", "Smith", is_active=False)

        cases = [
            ("?search=bob", ["agent@abc.com"]),
            ("?search=alice%20admin", ["admin@abc.com"]),
            ("?search=ABC.COM", ["admin@abc.com", "agent@abc.com", "dave@abc.com"]),
            ("?search=carol", []),  # a customer, even though the name matches
            ("?role=AGENT", ["agent@abc.com", "dave@abc.com"]),
            ("?is_active=false", ["dave@abc.com"]),
            ("?role=AGENT&is_active=true", ["agent@abc.com"]),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(self.list_emails(query), expected)

    def test_invalid_filters_are_rejected(self):
        for query, field in (("?role=CUSTOMER", "role"), ("?is_active=maybe", "is_active")):
            with self.subTest(query=query):
                response = self.client.get(members_url(self.abc) + query)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), [field])

    def test_admin_retrieves_an_employee(self):
        response = self.client.get(members_url(self.abc, f"{self.abc_agent.pk}/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {key: response.json()[key] for key in ("email", "first_name", "role", "is_active")},
            {"email": "agent@abc.com", "first_name": "Bob", "role": "AGENT", "is_active": True},
        )

    def test_customer_memberships_are_outside_employee_management(self):
        customer = self.abc_customer

        self.assertEqual(self.client.get(members_url(self.abc, f"{customer.pk}/")).status_code, 404)
        self.assertEqual(self.change_role(customer, "AGENT").status_code, 404)
        self.assertEqual(self.deactivate(customer).status_code, 404)
        customer.refresh_from_db()
        self.assertEqual((customer.role, customer.is_active), (MembershipRole.CUSTOMER, True))

    def test_admin_changes_an_employee_role(self):
        response = self.change_role(self.abc_agent, "ADMIN")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "ADMIN")
        self.abc_agent.refresh_from_db()
        self.assertEqual(self.abc_agent.role, MembershipRole.ADMIN)
        # The new admin can now use the admin endpoints.
        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.client.get(members_url(self.abc)).status_code, 200)

    def test_only_employee_roles_can_be_assigned(self):
        for role in ("CUSTOMER", "SUPER_ADMIN", ""):
            with self.subTest(role=role):
                response = self.change_role(self.abc_agent, role)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), ["role"])
        self.abc_agent.refresh_from_db()
        self.assertEqual(self.abc_agent.role, MembershipRole.AGENT)

    def test_agents_and_customers_cannot_manage_employees(self):
        dave = self.add_member(self.abc, "dave@abc.com", MembershipRole.AGENT, is_active=False)
        for membership in (self.abc_agent, self.abc_customer):
            with self.subTest(role=membership.role):
                self.authenticate(membership.user)

                # e.g. an agent promoting themselves
                self.assertEqual(self.change_role(membership, "ADMIN").status_code, 403)
                self.assertEqual(self.deactivate(self.abc_admin).status_code, 403)
                reactivate_url = members_url(self.abc, f"{dave.pk}/reactivate/")
                self.assertEqual(self.client.post(reactivate_url).status_code, 403)
                self.assertEqual(self.invite().status_code, 403)

        self.abc_agent.refresh_from_db()
        self.abc_admin.refresh_from_db()
        dave.refresh_from_db()
        self.assertEqual(self.abc_agent.role, MembershipRole.AGENT)
        self.assertTrue(self.abc_admin.is_active)
        self.assertFalse(dave.is_active)

    def test_agents_can_view_employees_but_customers_cannot(self):
        # Agents need the list to choose ticket assignees.
        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.list_emails(), ["admin@abc.com", "agent@abc.com"])
        response = self.client.get(members_url(self.abc, f"{self.abc_admin.pk}/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "admin@abc.com")
        # Still scoped to the agent's own organisation.
        self.assertEqual(self.client.get(members_url(self.abc, f"{self.xyz_admin.pk}/")).status_code, 404)
        self.assertEqual(self.client.get(members_url(self.xyz)).status_code, 403)

        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.client.get(members_url(self.abc)).status_code, 403)
        self.assertEqual(self.client.get(members_url(self.abc, f"{self.abc_admin.pk}/")).status_code, 403)

    def test_deactivated_agents_lose_read_access(self):
        self.deactivate(self.abc_agent)
        self.authenticate(self.abc_agent.user)

        self.assertEqual(self.client.get(members_url(self.abc)).status_code, 403)

    def test_deactivation_removes_access_to_one_organisation_only(self):
        # Dana administers both organisations.
        dana_abc = self.add_member(self.abc, "dana@abc.com", MembershipRole.ADMIN)
        dana_xyz = self.add_member(self.xyz, "dana@abc.com", MembershipRole.ADMIN)

        response = self.deactivate(dana_abc)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        dana_abc.refresh_from_db()
        dana_xyz.refresh_from_db()
        self.assertFalse(dana_abc.is_active)
        self.assertTrue(dana_xyz.is_active)
        self.assertTrue(dana_abc.user.is_active)

        self.authenticate(dana_abc.user)
        self.assertEqual(self.client.get(members_url(self.abc)).status_code, 403)
        self.assertEqual(self.client.get(members_url(self.xyz)).status_code, 200)

    def test_reactivation_restores_access(self):
        dana = self.add_member(self.abc, "dana@abc.com", MembershipRole.ADMIN, is_active=False)

        response = self.client.post(members_url(self.abc, f"{dana.pk}/reactivate/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["is_active"], response.json()["role"]), (True, "ADMIN"))
        self.authenticate(dana.user)
        self.assertEqual(self.client.get(members_url(self.abc)).status_code, 200)

    def test_last_active_admin_cannot_be_demoted_or_deactivated(self):
        # An admin whose account is inactive doesn't count as an active admin.
        dormant = self.add_member(self.abc, "dormant@abc.com", MembershipRole.ADMIN)
        dormant.user.is_active = False
        dormant.user.save()

        for response in (self.change_role(self.abc_admin, "AGENT"), self.deactivate(self.abc_admin)):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), {"non_field_errors": [LAST_ACTIVE_ADMIN]})
        self.abc_admin.refresh_from_db()
        self.assertEqual((self.abc_admin.role, self.abc_admin.is_active), (MembershipRole.ADMIN, True))

        # With a second active admin, the same change is allowed.
        self.add_member(self.abc, "second@abc.com", MembershipRole.ADMIN)
        self.assertEqual(self.change_role(self.abc_admin, "AGENT").status_code, 200)

    def test_memberships_of_another_organisation_cannot_be_reached(self):
        foreign = self.xyz_admin

        # Through ABC's routes the XYZ membership doesn't exist...
        self.assertEqual(self.client.get(members_url(self.abc, f"{foreign.pk}/")).status_code, 404)
        self.assertEqual(self.change_role(foreign, "AGENT").status_code, 404)
        self.assertEqual(self.deactivate(foreign).status_code, 404)
        # ...and XYZ's routes require XYZ membership.
        self.assertEqual(self.client.get(members_url(self.xyz)).status_code, 403)
        self.assertEqual(self.deactivate(foreign, organization=self.xyz).status_code, 403)

        foreign.refresh_from_db()
        self.assertEqual((foreign.role, foreign.is_active), (MembershipRole.ADMIN, True))
        self.assertEqual(Membership.objects.count(), 4)
