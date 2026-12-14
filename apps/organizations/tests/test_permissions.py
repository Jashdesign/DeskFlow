from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import path
from rest_framework.generics import RetrieveAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from ..mixins import OrganizationContextMixin
from ..models import Membership, MembershipRole, Organization
from ..permissions import (
    IsOrganizationAdmin,
    IsOrganizationAgent,
    IsOrganizationCustomer,
    IsOrganizationMember,
    IsOrganizationStaff,
)
from ..serializers import EmployeeSerializer
from .helpers import PASSWORD, TenantAPITestCase

User = get_user_model()

ALLOWED_ROLES = {
    IsOrganizationMember: {MembershipRole.ADMIN, MembershipRole.AGENT, MembershipRole.CUSTOMER},
    IsOrganizationStaff: {MembershipRole.ADMIN, MembershipRole.AGENT},
    IsOrganizationAdmin: {MembershipRole.ADMIN},
    IsOrganizationAgent: {MembershipRole.AGENT},
    IsOrganizationCustomer: {MembershipRole.CUSTOMER},
}


class RoleProbeView(OrganizationContextMixin, APIView):
    def get(self, request, organization_slug):
        return Response({"role": request.membership.role})


class UnscopedMembershipView(OrganizationContextMixin, RetrieveAPIView):
    """Deliberately forgets to filter by organisation."""

    queryset = Membership.objects.all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsOrganizationMember]
    lookup_url_kwarg = "membership_id"


urlpatterns = [
    path(
        f"{permission.__name__}/<slug:organization_slug>/",
        RoleProbeView.as_view(permission_classes=[permission]),
    )
    for permission in ALLOWED_ROLES
] + [
    path(
        "member-and-staff/<slug:organization_slug>/",
        RoleProbeView.as_view(permission_classes=[IsOrganizationMember, IsOrganizationStaff]),
    ),
    path("unscoped/<slug:organization_slug>/<int:membership_id>/", UnscopedMembershipView.as_view()),
]


@override_settings(ROOT_URLCONF=__name__)
class OrganizationPermissionTests(TenantAPITestCase):
    def test_each_permission_admits_only_its_roles(self):
        for permission, allowed_roles in ALLOWED_ROLES.items():
            for membership in (self.abc_admin, self.abc_agent, self.abc_customer):
                with self.subTest(permission=permission.__name__, role=membership.role):
                    self.authenticate(membership.user)
                    response = self.client.get(f"/{permission.__name__}/abc-technologies/")

                    expected = 200 if membership.role in allowed_roles else 403
                    self.assertEqual(response.status_code, expected)

    def test_an_active_membership_in_that_organisation_is_required(self):
        outsider = User.objects.create_user(email="outsider@example.com", password=PASSWORD)
        former_agent = self.add_member(self.abc, "former@abc.com", MembershipRole.AGENT, is_active=False)
        # Platform flags grant no tenant access.
        super_admin = User.objects.create_superuser(email="root@deskflow.com", password=PASSWORD)

        for user in (outsider, former_agent.user, super_admin, self.xyz_admin.user):
            with self.subTest(user=user.email):
                self.authenticate(user)
                response = self.client.get("/IsOrganizationMember/abc-technologies/")

                self.assertEqual(response.status_code, 403)
                self.assertEqual(
                    response.json(), {"detail": "You are not an active member of this organization."}
                )

    def test_anonymous_requests_are_unauthenticated(self):
        self.assertEqual(self.client.get("/IsOrganizationMember/abc-technologies/").status_code, 401)

    def test_inactive_organisation_is_rejected_even_for_its_admin(self):
        Organization.objects.filter(pk=self.abc.pk).update(is_active=False)
        self.authenticate(self.abc_admin.user)

        response = self.client.get("/IsOrganizationAdmin/abc-technologies/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Organization not found."})

    def test_a_role_in_one_organisation_does_not_carry_over_to_another(self):
        # ABC's admin is only a customer at XYZ.
        self.add_member(self.xyz, "admin@abc.com", MembershipRole.CUSTOMER)
        self.authenticate(self.abc_admin.user)

        self.assertEqual(self.client.get("/IsOrganizationAdmin/abc-technologies/").status_code, 200)
        self.assertEqual(self.client.get("/IsOrganizationAdmin/xyz-solutions/").status_code, 403)
        self.assertEqual(self.client.get("/IsOrganizationStaff/xyz-solutions/").status_code, 403)
        self.assertEqual(self.client.get("/IsOrganizationCustomer/xyz-solutions/").status_code, 200)

    def test_membership_is_looked_up_once_per_request(self):
        self.authenticate(self.abc_agent.user)

        # Organisation, user (JWT) and one membership query for both permissions.
        with self.assertNumQueries(3):
            response = self.client.get("/member-and-staff/abc-technologies/")

        self.assertEqual(response.json(), {"role": "AGENT"})

    def test_object_level_check_blocks_records_of_another_organisation(self):
        self.authenticate(self.abc_admin.user)

        own = self.client.get(f"/unscoped/abc-technologies/{self.abc_agent.pk}/")
        foreign = self.client.get(f"/unscoped/abc-technologies/{self.xyz_admin.pk}/")

        self.assertEqual(own.status_code, 200)
        self.assertEqual(foreign.status_code, 403)
        self.assertNotIn("admin@xyz.com", foreign.content.decode())
