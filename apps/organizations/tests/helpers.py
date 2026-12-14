"""Shared setup for the organisation-level (tenant) API tests."""

import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE

from ..models import Membership, MembershipRole, Organization

User = get_user_model()

PASSWORD = "Str0ng-Passw0rd!"


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
    FRONTEND_URL="https://app.deskflow.test",
)
class TenantAPITestCase(APITestCase):
    """
    ABC Technologies has an admin, an agent and a customer; XYZ Solutions has
    an admin. The fixtures are Memberships; use ``.user`` for the account.
    """

    @classmethod
    def setUpTestData(cls):
        cls.abc = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        cls.xyz = Organization.objects.create(name="XYZ Solutions", email="support@xyz.com")
        cls.abc_admin = cls.add_member(cls.abc, "admin@abc.com", MembershipRole.ADMIN, "Alice", "Admin")
        cls.abc_agent = cls.add_member(cls.abc, "agent@abc.com", MembershipRole.AGENT, "Bob", "Agent")
        cls.abc_customer = cls.add_member(
            cls.abc, "customer@abc.com", MembershipRole.CUSTOMER, "Carol", "Customer"
        )
        cls.xyz_admin = cls.add_member(cls.xyz, "admin@xyz.com", MembershipRole.ADMIN, "Xavier", "Admin")

    @staticmethod
    def add_member(organization, email, role, first_name="", last_name="", is_active=True):
        """Add a membership, creating the user unless the email already has an account."""
        user = User.objects.filter(email=email).first() or User.objects.create_user(
            email=email, password=PASSWORD, first_name=first_name, last_name=last_name
        )
        return Membership.objects.create(
            user=user, organization=organization, role=role, is_active=is_active
        )

    def setUp(self):
        cache.clear()  # reset rate-limit counters between tests

    def authenticate(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")

    def invite(self, email="new.agent@example.com", role="AGENT", organization=None):
        organization = organization or self.abc
        # The invitation email is sent on commit, which TestCase never reaches.
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/v1/organizations/{organization.slug}/invitations/",
                {"email": email, "role": role},
                format="json",
            )

    def token_from_last_email(self):
        return re.search(r"/accept-invitation/([^/\s]+)/", mail.outbox[-1].body).group(1)
