from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .. import services
from ..models import Invitation, InvitationStatus, Membership, MembershipRole, Organization
from ..serializers import InvitationAcceptSerializer
from .helpers import PASSWORD, TenantAPITestCase

User = get_user_model()

ACCEPT_URL = "/api/v1/invitations/accept/"
CHECK_URL = "/api/v1/invitations/check/"
LOGIN_URL = "/api/v1/auth/login/"
NEW_PASSWORD = "An0ther-Str0ng-Pass!"


class InvitationAcceptanceTests(TenantAPITestCase):
    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_admin.user)
        self.token = self.send_invitation("new.agent@example.com", "AGENT")
        self.invitation = Invitation.objects.get(email="new.agent@example.com")
        self.client.credentials()

    def send_invitation(self, email, role):
        response = self.invite(email=email, role=role)
        self.assertEqual(response.status_code, 201, response.content)
        return self.token_from_last_email()

    def new_account_data(self, **overrides):
        data = {
            "token": self.token,
            "first_name": "Nina",
            "last_name": "Newman",
            "password": NEW_PASSWORD,
            "confirm_password": NEW_PASSWORD,
        }
        data.update(overrides)
        return data

    def accept(self, data):
        return self.client.post(ACCEPT_URL, data, format="json")

    def assertStillPending(self):
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.status, InvitationStatus.PENDING)
        self.assertFalse(User.objects.filter(email="new.agent@example.com").exists())

    def test_new_employee_accepts_and_can_log_in(self):
        response = self.accept(self.new_account_data())

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            response.json(),
            {
                "message": "Invitation accepted.",
                "organization": {
                    "name": "ABC Technologies",
                    "slug": "abc-technologies",
                    "email": "support@abc.com",
                    "portal_url": self.abc.portal_url,
                },
                "role": "AGENT",
            },
        )

        user = User.objects.get(email="new.agent@example.com")
        self.assertEqual((user.first_name, user.last_name), ("Nina", "Newman"))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertTrue(user.check_password(NEW_PASSWORD))
        membership = Membership.objects.get(user=user)
        self.assertEqual(
            (membership.organization, membership.role, membership.is_active),
            (self.abc, MembershipRole.AGENT, True),
        )
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.status, InvitationStatus.ACCEPTED)
        self.assertIsNotNone(self.invitation.accepted_at)

        login = self.client.post(
            LOGIN_URL, {"email": "new.agent@example.com", "password": NEW_PASSWORD}, format="json"
        )
        self.assertEqual(login.status_code, 200)

    def test_existing_user_accepts_while_logged_in(self):
        self.authenticate(self.abc_admin.user)
        token = self.send_invitation("admin@xyz.com", "ADMIN")
        self.authenticate(self.xyz_admin.user)

        response = self.accept({"token": token})

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["role"], "ADMIN")
        user = self.xyz_admin.user
        self.assertEqual(User.objects.filter(email="admin@xyz.com").count(), 1)
        self.assertEqual(
            set(user.memberships.values_list("organization__slug", "role", "is_active")),
            {("xyz-solutions", "ADMIN", True), ("abc-technologies", "ADMIN", True)},
        )

    def test_existing_account_must_log_in_to_accept(self):
        self.authenticate(self.abc_admin.user)
        token = self.send_invitation("admin@xyz.com", "AGENT")
        self.client.credentials()

        response = self.accept(self.new_account_data(token=token))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"non_field_errors": [services.ACCOUNT_EXISTS]})
        self.xyz_admin.user.refresh_from_db()
        self.assertTrue(self.xyz_admin.user.check_password(PASSWORD))
        self.assertFalse(Membership.objects.filter(user=self.xyz_admin.user, organization=self.abc).exists())

    def test_inactive_account_cannot_bypass_verification(self):
        unverified = User.objects.create_user(
            email="unverified@example.com", password=PASSWORD, is_active=False
        )
        self.authenticate(self.abc_admin.user)
        token = self.send_invitation("unverified@example.com", "AGENT")

        self.client.credentials()
        anonymous = self.accept(self.new_account_data(token=token))
        # A token issued before the account was deactivated, say.
        with self.assertLogs("rest_framework_simplejwt", "WARNING"):
            self.authenticate(unverified)
        with_jwt = self.accept({"token": token})

        self.assertEqual(anonymous.status_code, 400)
        self.assertEqual(with_jwt.status_code, 401)
        unverified.refresh_from_db()
        self.assertFalse(unverified.is_active)
        self.assertTrue(unverified.check_password(PASSWORD))
        self.assertFalse(unverified.memberships.exists())

    def test_another_user_cannot_accept(self):
        self.authenticate(self.xyz_admin.user)

        response = self.accept({"token": self.token})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "This invitation was sent to a different email address."})
        self.assertFalse(self.xyz_admin.user.memberships.filter(organization=self.abc).exists())
        self.assertStillPending()

    def test_used_token_cannot_be_reused(self):
        self.assertEqual(self.accept(self.new_account_data()).status_code, 201)

        response = self.accept(self.new_account_data(first_name="Mallory"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"token": ["This invitation has already been used."]})
        self.assertEqual(User.objects.get(email="new.agent@example.com").first_name, "Nina")
        self.assertEqual(Membership.objects.filter(user__email="new.agent@example.com").count(), 1)

    def test_invalid_expired_and_revoked_tokens_are_rejected(self):
        cases = [
            ("unknown token", {}, services.INVITATION_INVALID),
            ("expired", {"expires_at": timezone.now() - timedelta(seconds=1)}, "This invitation has expired."),
            ("revoked", {"status": InvitationStatus.REVOKED}, "This invitation has been revoked."),
        ]
        for case, changes, message in cases:
            with self.subTest(case):
                Invitation.objects.filter(pk=self.invitation.pk).update(**changes)
                token = "not-a-real-token" if case == "unknown token" else self.token

                response = self.accept(self.new_account_data(token=token))

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"token": [message]})
                self.assertFalse(User.objects.filter(email="new.agent@example.com").exists())

    def test_a_link_can_be_checked_without_accepting_it(self):
        def check(token):
            return self.client.post(CHECK_URL, {"token": token}, format="json")

        # Checking ignores a signed-in user: it never accepts the invitation.
        self.authenticate(self.abc_agent.user)
        self.assertEqual(check(self.token).status_code, 204)
        self.assertStillPending()
        self.assertEqual(check("not-a-real-token").json(), {"token": [services.INVITATION_INVALID]})

        Invitation.objects.filter(pk=self.invitation.pk).update(status=InvitationStatus.REVOKED)
        response = check(self.token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"token": ["This invitation has been revoked."]})

    def test_invitation_of_a_deactivated_organisation_is_rejected(self):
        Organization.objects.filter(pk=self.abc.pk).update(is_active=False)

        response = self.accept(self.new_account_data())

        self.assertEqual(response.json(), {"token": [services.INVITATION_INVALID]})
        self.assertStillPending()

    def test_new_account_details_are_validated(self):
        cases = [
            ({"first_name": None, "password": None},
             {"first_name", "password"}),
            ({"confirm_password": "Different-Passw0rd!"}, {"confirm_password"}),
            ({"password": "12345678", "confirm_password": "12345678"}, {"password"}),
            ({"password": "new.agent@example", "confirm_password": "new.agent@example"}, {"password"}),
        ]
        for overrides, error_fields in cases:
            with self.subTest(overrides=overrides):
                data = {
                    key: value
                    for key, value in self.new_account_data(**overrides).items()
                    if value is not None
                }
                response = self.accept(data)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(set(response.json()), error_fields)
                self.assertStillPending()

    def test_existing_member_cannot_accept_a_second_membership(self):
        # Created directly: the invite endpoint already refuses existing members.
        token = "token-for-a-current-agent"
        Invitation.objects.create(
            organization=self.abc, email="agent@abc.com", role="ADMIN",
            token_digest=services.hash_token(token),
            expires_at=timezone.now() + timedelta(days=1),
        )
        self.authenticate(self.abc_agent.user)

        response = self.accept({"token": token})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"non_field_errors": [services.ALREADY_MEMBER]})
        self.assertEqual(
            list(self.abc_agent.user.memberships.values_list("role", flat=True)), [MembershipRole.AGENT]
        )

    def test_concurrent_acceptance_creates_one_membership(self):
        # Both requests pass validation before either saves. The second one's
        # re-check under the row lock then finds the invitation accepted.
        context = {"request": SimpleNamespace(user=AnonymousUser())}
        first, second = (
            InvitationAcceptSerializer(data=self.new_account_data(), context=context) for _ in range(2)
        )
        self.assertTrue(first.is_valid())
        self.assertTrue(second.is_valid())

        first.save()
        with self.assertRaises(ValidationError) as raised:
            second.save()

        self.assertEqual(raised.exception.detail, {"token": ["This invitation has already been used."]})
        self.assertEqual(User.objects.filter(email="new.agent@example.com").count(), 1)
        self.assertEqual(Membership.objects.filter(user__email="new.agent@example.com").count(), 1)
