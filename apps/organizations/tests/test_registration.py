import re
import time
from smtplib import SMTPException
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail, signing
from django.core.cache import cache
from django.db import DatabaseError, IntegrityError
from django.test import TestCase, override_settings
from rest_framework.test import APITestCase

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE

from .. import services
from ..models import Membership, MembershipRole, Organization
from ..serializers import EMAIL_UNAVAILABLE, REGISTRATION_SUCCESS, CompanyRegistrationSerializer

User = get_user_model()

REGISTER_URL = "/api/v1/organizations/register/"
VERIFY_EMAIL_URL = "/api/v1/organizations/verify-email/"
LOGIN_URL = "/api/v1/auth/login/"
PASSWORD = "Str0ng-Passw0rd!"


def registration_data(**overrides):
    data = {
        "company_name": "Acme Support",
        "company_email": "Support@Acme.com",
        "contact_number": "+1 (555) 123-4567",
        "website": "https://acme.com",
        "admin_first_name": "Jane",
        "admin_last_name": "Doe",
        "admin_email": "Jane.Doe@Acme.com",
        "password": PASSWORD,
        "confirm_password": PASSWORD,
    }
    data.update(overrides)
    return data


def service_data(**overrides):
    data = registration_data(**overrides)
    del data["confirm_password"]
    return data


# A fast hasher keeps the suite quick; the tests only need to see that
# passwords are hashed, not how strongly.
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    FRONTEND_URL="https://app.deskflow.test",
    ORGANIZATION_PORTAL_URL="https://{slug}.deskflow.test",
    CACHES=LOCAL_MEMORY_CACHE,
)
class RegistrationTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # reset rate-limit counters between tests

    def register(self, **overrides):
        # The verification email is sent on commit, which TestCase never reaches.
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(REGISTER_URL, registration_data(**overrides), format="json")

    def assertNothingCreated(self):
        self.assertFalse(Organization.objects.exists())
        self.assertFalse(Membership.objects.exists())
        self.assertEqual(len(mail.outbox), 0)


class CompanyRegistrationTests(RegistrationTestCase):
    def test_registration_creates_organisation_inactive_admin_and_membership(self):
        response = self.register()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            response.json(),
            {
                "message": REGISTRATION_SUCCESS,
                "organization": {
                    "name": "Acme Support",
                    "slug": "acme-support",
                    "email": "support@acme.com",
                    "portal_url": "https://acme-support.deskflow.test",
                },
                "admin": {"email": "jane.doe@acme.com", "verification_required": True},
            },
        )

        organization = Organization.objects.get()
        self.assertEqual(organization.contact_number, "+15551234567")
        self.assertEqual(organization.website, "https://acme.com")

        admin = User.objects.get()
        self.assertEqual((admin.first_name, admin.last_name), ("Jane", "Doe"))
        self.assertFalse(admin.is_active)
        self.assertNotEqual(admin.password, PASSWORD)
        self.assertTrue(admin.check_password(PASSWORD))

        membership = Membership.objects.get()
        self.assertEqual(
            (membership.user, membership.organization, membership.role),
            (admin, organization, MembershipRole.ADMIN),
        )

    def test_admin_never_receives_platform_permissions(self):
        response = self.register(is_superuser=True, is_staff=True, role="SUPER_ADMIN")

        self.assertEqual(response.status_code, 201, response.content)
        admin = User.objects.get()
        self.assertFalse(admin.is_superuser)
        self.assertFalse(admin.is_staff)
        self.assertFalse(admin.user_permissions.exists())
        self.assertEqual(Membership.objects.get().role, MembershipRole.ADMIN)

    def test_verification_email_is_sent_to_the_admin(self):
        response = self.register()

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["jane.doe@acme.com"])
        self.assertIn("Acme Support", email.subject)
        match = re.search(r"https://app\.deskflow\.test/verify-email/([^/\s]+)/", email.body)
        self.assertIsNotNone(match)
        self.assertNotIn(PASSWORD, email.body)
        self.assertNotIn(match.group(1), response.content.decode())

    def test_resubmitting_the_same_registration_is_rejected(self):
        self.register()
        response = self.register()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"admin_email": [EMAIL_UNAVAILABLE]})
        self.assertEqual(Organization.objects.count(), 1)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_existing_account_email_is_rejected_with_a_generic_message(self):
        existing = User.objects.create_user(email="jane.doe@acme.com", password="Other-Pass-123")

        response = self.register(admin_email="JANE.DOE@ACME.COM")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"admin_email": [EMAIL_UNAVAILABLE]})
        self.assertEqual(User.objects.get(), existing)
        existing.refresh_from_db()
        self.assertTrue(existing.check_password("Other-Pass-123"))
        self.assertNothingCreated()

    def test_same_company_name_gets_a_unique_slug(self):
        self.register()
        response = self.register(admin_email="john@other-acme.com")

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["organization"]["slug"], "acme-support-2")
        self.assertEqual(
            sorted(Organization.objects.values_list("slug", flat=True)),
            ["acme-support", "acme-support-2"],
        )

    def test_password_mismatch_is_rejected(self):
        response = self.register(confirm_password="Different-Passw0rd!")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"confirm_password": ["Passwords do not match."]})
        self.assertFalse(User.objects.exists())
        self.assertNothingCreated()

    def test_weak_passwords_are_rejected(self):
        cases = [
            ("12345", "This password is too short. It must contain at least 8 characters."),
            ("jane.doe@acme", "The password is too similar to the email address."),
        ]
        for password, expected_error in cases:
            with self.subTest(password=password):
                response = self.register(password=password, confirm_password=password)

                self.assertEqual(response.status_code, 400)
                self.assertIn(expected_error, response.json()["password"])
                self.assertFalse(User.objects.exists())
                self.assertNothingCreated()

    def test_invalid_fields_are_rejected(self):
        cases = [
            ("company_email", "not-an-email"),
            ("admin_email", "jane@"),
            ("contact_number", "call me maybe"),
            ("contact_number", "12345"),
            ("website", "not a url"),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                response = self.register(**{field: value})

                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), [field])
                self.assertFalse(User.objects.exists())
                self.assertNothingCreated()

    def test_emails_longer_than_254_characters_are_rejected(self):
        # Django accepts addresses of up to 320 characters; the columns hold 254.
        too_long = "a" * 243 + "@example.com"
        for field in ("company_email", "admin_email"):
            with self.subTest(field=field):
                response = self.register(**{field: too_long})

                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(), {field: ["Ensure this field has no more than 254 characters."]}
                )
                self.assertFalse(User.objects.exists())
                self.assertNothingCreated()

        longest = "b" * 242 + "@example.com"
        response = self.register(company_email=longest, admin_email=longest)
        self.assertEqual(response.status_code, 201, response.content)

    def test_required_fields_are_reported(self):
        response = self.client.post(REGISTER_URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.json()),
            {
                "company_name",
                "company_email",
                "admin_first_name",
                "admin_last_name",
                "admin_email",
                "password",
                "confirm_password",
            },
        )

    def test_stale_authorization_header_does_not_block_registration(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer expired-or-invalid-token")

        self.assertEqual(self.register().status_code, 201)

    def test_email_claimed_by_a_concurrent_registration_is_rejected(self):
        # Simulates another request creating the user between validation and insert.
        User.objects.create_user(email="jane.doe@acme.com")
        skip_check = mock.patch.object(
            CompanyRegistrationSerializer, "validate_admin_email", lambda self, value: value.lower()
        )
        with skip_check:
            response = self.register()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"admin_email": [EMAIL_UNAVAILABLE]})
        self.assertEqual(User.objects.count(), 1)
        self.assertNothingCreated()

    def test_email_delivery_failure_keeps_the_registration(self):
        with (
            mock.patch("apps.organizations.emails.send_mail", side_effect=SMTPException("down")),
            self.assertLogs("django", level="ERROR"),
        ):
            response = self.register()

        self.assertEqual(response.status_code, 201)
        self.assertTrue(Membership.objects.filter(user__email="jane.doe@acme.com").exists())


class RegistrationServiceTests(TestCase):
    def test_failure_part_way_through_rolls_everything_back(self):
        with (
            self.captureOnCommitCallbacks() as callbacks,
            mock.patch.object(Membership.objects, "create", side_effect=DatabaseError),
            self.assertRaises(DatabaseError),
        ):
            services.register_company(**service_data())

        self.assertFalse(Organization.objects.exists())
        self.assertFalse(User.objects.exists())
        self.assertEqual(callbacks, [])

    def test_slug_taken_by_a_concurrent_registration_is_retried(self):
        existing = Organization.objects.create(name="Acme Support", email="old@acme.com")
        # The first attempt picks the slug a concurrent request has just committed.
        with mock.patch.object(
            Organization, "_generate_unique_slug", side_effect=["acme-support", "acme-support-2"]
        ):
            membership = services.register_company(**service_data())

        self.assertEqual(membership.organization.slug, "acme-support-2")
        existing.refresh_from_db()
        self.assertEqual(existing.slug, "acme-support")
        self.assertEqual(User.objects.count(), 1)

    def test_gives_up_after_repeated_slug_collisions(self):
        Organization.objects.create(name="Acme Support", email="old@acme.com")

        with (
            mock.patch.object(Organization, "_generate_unique_slug", return_value="acme-support"),
            self.assertRaises(IntegrityError),
        ):
            services.register_company(**service_data())

        self.assertEqual(Organization.objects.count(), 1)
        self.assertFalse(User.objects.exists())


class EmailVerificationTests(RegistrationTestCase):
    def setUp(self):
        super().setUp()
        self.register()
        self.admin = User.objects.get()
        self.token = re.search(r"/verify-email/([^/\s]+)/", mail.outbox[0].body).group(1)

    def verify(self, token):
        return self.client.post(VERIFY_EMAIL_URL, {"token": token}, format="json")

    def login(self):
        return self.client.post(
            LOGIN_URL, {"email": "jane.doe@acme.com", "password": PASSWORD}, format="json"
        )

    def test_admin_can_log_in_only_after_verifying(self):
        self.assertEqual(self.login().status_code, 401)

        response = self.verify(self.token)

        self.assertEqual(response.status_code, 200)
        # Verification must not log the user in.
        self.assertEqual(response.json(), {"detail": "Your email has been verified. You can now log in."})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        login = self.login()
        self.assertEqual(login.status_code, 200)
        self.assertIn("access", login.json())

    def test_verification_link_works_only_once(self):
        self.assertEqual(self.verify(self.token).status_code, 200)

        response = self.verify(self.token)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"token": ["This email address has already been verified."]})

        # A deactivated admin can't use the old link to reactivate themselves.
        self.login()
        User.objects.filter(pk=self.admin.pk).update(is_active=False)
        self.assertEqual(self.verify(self.token).status_code, 400)
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_active)

    def test_invalid_tokens_are_rejected(self):
        tampered = self.token[:-1] + ("x" if self.token[-1] != "x" else "y")
        # Same payload, signed with the right key but for a different purpose.
        other_purpose = signing.dumps({"user_id": self.admin.pk, "email": self.admin.email})

        for payload in ({}, {"token": ""}, {"token": "not-a-token"}, {"token": tampered},
                        {"token": other_purpose}):
            with self.subTest(payload=payload):
                response = self.client.post(VERIFY_EMAIL_URL, payload, format="json")

                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), ["token"])
                self.admin.refresh_from_db()
                self.assertFalse(self.admin.is_active)

    def test_expired_token_is_rejected(self):
        after_expiry = time.time() + settings.EMAIL_VERIFICATION_TIMEOUT + 60
        with mock.patch("django.core.signing.time.time", return_value=after_expiry):
            response = self.verify(self.token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"token": ["This verification link has expired."]})
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_active)


class RegistrationThrottlingTests(RegistrationTestCase):
    def test_registration_is_limited_per_ip_address(self):
        for _ in range(5):
            self.assertEqual(self.client.post(REGISTER_URL, {}, format="json").status_code, 400)

        response = self.client.post(REGISTER_URL, registration_data(), format="json")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
        self.assertFalse(Organization.objects.exists())

    def test_email_verification_is_limited_per_ip_address(self):
        for _ in range(10):
            response = self.client.post(VERIFY_EMAIL_URL, {"token": "invalid"}, format="json")
            self.assertEqual(response.status_code, 400)

        response = self.client.post(VERIFY_EMAIL_URL, {"token": "invalid"}, format="json")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
