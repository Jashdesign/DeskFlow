from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import path
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from ..mixins import OrganizationContextMixin
from ..models import Organization

User = get_user_model()


class OrganizationResolvedBeforePermissions(BasePermission):
    def has_permission(self, request, view):
        return getattr(request, "organization", None) is not None


class OrganizationSlugSerializer(serializers.Serializer):
    organization = serializers.SerializerMethodField()

    def get_organization(self, obj) -> str:
        return self.context["request"].organization.slug


class CustomerPortalView(OrganizationContextMixin, GenericAPIView):
    """Shaped like a future public customer-portal endpoint."""

    authentication_classes = []
    permission_classes = [OrganizationResolvedBeforePermissions]
    serializer_class = OrganizationSlugSerializer

    def get(self, request, organization_slug):
        return Response(
            {
                "request_organization_id": request.organization.pk,
                "view_organization_id": self.organization.pk,
                "serializer_organization": self.get_serializer({}).data["organization"],
            }
        )


class StaffPortalView(OrganizationContextMixin, GenericAPIView):
    """Shaped like a future staff endpoint: default JWT authentication applies."""

    def get(self, request, organization_slug):
        return Response({"organization": self.organization.slug})


urlpatterns = [
    path("api/v1/public/<slug:organization_slug>/", CustomerPortalView.as_view()),
    path("api/v1/organizations/<slug:organization_slug>/", StaffPortalView.as_view()),
]


@override_settings(ROOT_URLCONF=__name__)
class OrganizationContextTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.abc = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        cls.xyz = Organization.objects.create(name="XYZ Solutions", email="support@xyz.com")

    def test_organisation_is_resolved_once_and_shared_with_request_view_and_serializer(self):
        with self.assertNumQueries(1):
            response = self.client.get("/api/v1/public/abc-technologies/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "request_organization_id": self.abc.pk,
                "view_organization_id": self.abc.pk,
                "serializer_organization": "abc-technologies",
            },
        )

    def test_each_slug_resolves_to_its_own_organisation(self):
        for organization in (self.abc, self.xyz):
            with self.subTest(slug=organization.slug):
                response = self.client.get(f"/api/v1/public/{organization.slug}/")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["request_organization_id"], organization.pk)

    def test_unknown_and_inactive_organisations_get_the_same_404(self):
        Organization.objects.create(name="Dormant Corp", email="info@dormant.com", is_active=False)

        for slug in ("does-not-exist", "dormant-corp"):
            for portal in ("public", "organizations"):
                with self.subTest(slug=slug, portal=portal):
                    response = self.client.get(f"/api/v1/{portal}/{slug}/")

                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"detail": "Organization not found."})

    def test_malformed_slugs_never_reach_the_database(self):
        for url in ("/api/v1/public/abc%20technologies/", "/api/v1/public/abc.technologies/",
                    "/api/v1/public//"):
            with self.subTest(url=url), self.assertNumQueries(0):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_jwt_authentication_still_applies_on_staff_routes(self):
        self.assertEqual(self.client.get("/api/v1/organizations/abc-technologies/").status_code, 401)

        user = User.objects.create_user(email="agent@abc.com", password="Str0ng-Passw0rd!")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
        response = self.client.get("/api/v1/organizations/abc-technologies/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"organization": "abc-technologies"})
