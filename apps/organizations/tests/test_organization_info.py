from ..models import MembershipRole
from .helpers import TenantAPITestCase

NOT_A_MEMBER = {"detail": "You are not an active member of this organization."}
NOT_FOUND = {"detail": "Organization not found."}


def membership_url(slug):
    return f"/api/v1/organizations/{slug}/membership/"


def public_organization_url(slug):
    return f"/api/v1/public/{slug}/organization/"


class CurrentMembershipTests(TenantAPITestCase):
    def test_each_member_gets_their_own_membership_and_role(self):
        for membership in (self.abc_admin, self.abc_agent, self.abc_customer):
            with self.subTest(role=membership.role):
                self.authenticate(membership.user)

                response = self.client.get(membership_url(self.abc.slug))

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.json(),
                    {
                        "id": membership.pk,
                        "role": membership.role,
                        "organization": {"name": "ABC Technologies", "slug": self.abc.slug},
                    },
                )

    def test_the_role_comes_from_the_organization_in_the_url(self):
        customer_at_xyz = self.add_member(self.xyz, "admin@abc.com", MembershipRole.CUSTOMER)
        self.authenticate(self.abc_admin.user)

        body = self.client.get(membership_url(self.xyz.slug)).json()

        self.assertEqual((body["id"], body["role"]), (customer_at_xyz.pk, "CUSTOMER"))

    def test_outsiders_deactivated_members_and_anonymous_users_are_refused(self):
        self.authenticate(self.xyz_admin.user)
        response = self.client.get(membership_url(self.abc.slug))
        self.assertEqual((response.status_code, response.json()), (403, NOT_A_MEMBER))

        self.abc_agent.is_active = False
        self.abc_agent.save()
        self.authenticate(self.abc_agent.user)
        response = self.client.get(membership_url(self.abc.slug))
        self.assertEqual((response.status_code, response.json()), (403, NOT_A_MEMBER))

        self.client.credentials()
        self.assertEqual(self.client.get(membership_url(self.abc.slug)).status_code, 401)

    def test_unknown_and_inactive_organizations_get_the_same_404(self):
        self.abc.is_active = False
        self.abc.save()
        self.authenticate(self.abc_admin.user)

        for slug in (self.abc.slug, "no-such-company"):
            with self.subTest(slug=slug):
                response = self.client.get(membership_url(slug))
                self.assertEqual((response.status_code, response.json()), (404, NOT_FOUND))


class PublicOrganizationTests(TenantAPITestCase):
    def test_only_the_name_and_slug_are_public(self):
        # A stale token left in a browser must not break the public portal.
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-valid-token")

        response = self.client.get(public_organization_url(self.abc.slug))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"name": "ABC Technologies", "slug": self.abc.slug})

    def test_unknown_and_inactive_organizations_get_the_same_404(self):
        self.xyz.is_active = False
        self.xyz.save()

        for slug in (self.xyz.slug, "no-such-company"):
            with self.subTest(slug=slug):
                response = self.client.get(public_organization_url(slug))
                self.assertEqual((response.status_code, response.json()), (404, NOT_FOUND))
