import logging
from datetime import timedelta
from smtplib import SMTPException
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone

from .. import services
from ..models import Invitation, InvitationStatus, Membership, MembershipRole
from .helpers import TenantAPITestCase

User = get_user_model()

ACCEPT_URL = "/api/v1/invitations/accept/"


def invitations_url(organization, suffix=""):
    return f"/api/v1/organizations/{organization.slug}/invitations/{suffix}"


class InvitationTestCase(TenantAPITestCase):
    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_admin.user)

    def act(self, invitation, action, organization=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(invitations_url(organization or self.abc, f"{invitation.pk}/{action}/"))

    def expire(self, invitation):
        Invitation.objects.filter(pk=invitation.pk).update(expires_at=timezone.now() - timedelta(minutes=1))


class InvitationCreationTests(InvitationTestCase):
    def test_admin_invites_an_employee(self):
        response = self.invite(email=" New.Agent@Example.com ", role="AGENT")

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(
            set(body),
            {"id", "email", "role", "status", "invited_by", "expires_at", "accepted_at",
             "revoked_at", "created_at", "updated_at"},
        )
        self.assertEqual(
            (body["email"], body["role"], body["status"], body["invited_by"]),
            ("new.agent@example.com", "AGENT", "PENDING", "admin@abc.com"),
        )

        invitation = Invitation.objects.get()
        self.assertEqual(invitation.organization, self.abc)
        self.assertEqual(invitation.invited_by, self.abc_admin.user)
        self.assertAlmostEqual(
            invitation.expires_at, timezone.now() + timedelta(hours=72), delta=timedelta(minutes=1)
        )
        # Nothing exists for the invitee until they accept.
        self.assertFalse(User.objects.filter(email="new.agent@example.com").exists())

    def test_invitation_email_carries_a_token_that_is_stored_only_as_a_digest(self):
        response = self.invite()

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["new.agent@example.com"])
        self.assertIn("ABC Technologies", email.subject)
        self.assertIn("Alice Admin has invited you", email.body)
        self.assertIn("Support Agent", email.body)
        self.assertIn("https://app.deskflow.test/accept-invitation/", email.body)

        token = self.token_from_last_email()
        invitation = Invitation.objects.get()
        self.assertEqual(invitation.token_digest, services.hash_invitation_token(token))
        self.assertNotIn(token, response.content.decode())
        self.assertNotIn(invitation.token_digest, response.content.decode())

    def test_tokens_never_reach_the_logs(self):
        token = "known-invitation-token"
        with (
            mock.patch.object(services.secrets, "token_urlsafe", return_value=token),
            mock.patch("apps.organizations.emails.send_mail", side_effect=SMTPException("down")),
            self.assertLogs("django", level="WARNING") as logs,
        ):
            # Email delivery fails after commit (logged with a traceback),
            # then an acceptance attempt is rejected (logged as a 400).
            self.assertEqual(self.invite().status_code, 201)
            self.client.credentials()
            rejected = self.client.post(
                ACCEPT_URL, {"token": token, "password": "x", "confirm_password": "y"}, format="json"
            )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(Invitation.objects.get().token_digest, services.hash_invitation_token(token))
        logged = "\n".join(logging.Formatter().format(record) for record in logs.records)
        self.assertIn("SMTPException", logged)
        self.assertIn("Bad Request: /api/v1/invitations/accept/", logged)
        self.assertNotIn(token, logged)

    def test_agents_and_customers_cannot_invite(self):
        for membership in (self.abc_agent, self.abc_customer):
            with self.subTest(role=membership.role):
                self.authenticate(membership.user)

                self.assertEqual(self.invite().status_code, 403)

        self.assertFalse(Invitation.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_only_employee_roles_can_be_invited(self):
        for role in ("CUSTOMER", "SUPER_ADMIN", ""):
            with self.subTest(role=role):
                response = self.invite(role=role)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), ["role"])
        self.assertFalse(Invitation.objects.exists())

    def test_duplicate_pending_invitation_is_rejected(self):
        self.invite(email="new.agent@example.com")

        response = self.invite(email="NEW.AGENT@example.com", role="ADMIN")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"email": [services.PENDING_INVITATION_EXISTS]})
        self.assertEqual(Invitation.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

        # Another organisation can still invite the same person.
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.invite(email="new.agent@example.com", organization=self.xyz).status_code, 201)

    def test_concurrent_duplicate_is_rejected_by_the_database(self):
        self.invite()
        # Simulates a second request whose checks ran before the first one committed.
        with mock.patch.object(services, "_ensure_can_invite"):
            response = self.invite(role="ADMIN")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"email": [services.PENDING_INVITATION_EXISTS]})
        self.assertEqual(Invitation.objects.count(), 1)

    def test_expired_pending_invitation_does_not_block_a_new_one(self):
        self.invite()
        old = Invitation.objects.get()
        self.expire(old)

        self.assertEqual(self.invite().status_code, 201)
        old.refresh_from_db()
        self.assertEqual(old.status, InvitationStatus.EXPIRED)

    def test_members_of_the_organisation_cannot_be_invited(self):
        self.add_member(self.abc, "former@abc.com", MembershipRole.AGENT, is_active=False)

        for email in ("agent@abc.com", "Customer@ABC.com", "former@abc.com"):
            with self.subTest(email=email):
                response = self.invite(email=email)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"email": [services.EMAIL_ALREADY_MEMBER]})
        self.assertFalse(Invitation.objects.exists())

    def test_account_from_another_organisation_can_be_invited(self):
        response = self.invite(email="admin@xyz.com", role="ADMIN")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.filter(email="admin@xyz.com").count(), 1)
        self.assertFalse(Membership.objects.filter(user=self.xyz_admin.user, organization=self.abc).exists())


class InvitationManagementTests(InvitationTestCase):
    def test_admin_lists_invitations_newest_first_and_filters_by_status(self):
        for email in ("first@example.com", "second@example.com", "third@example.com"):
            self.invite(email=email)
        first, second, third = Invitation.objects.order_by("pk")
        self.expire(second)
        self.act(third, "revoke")
        Invitation.objects.create(
            organization=self.xyz, email="xyz@example.com", role="AGENT",
            token_digest="x" * 64, expires_at=timezone.now() + timedelta(days=1),
        )

        response = self.client.get(invitations_url(self.abc))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [(i["email"], i["status"]) for i in response.json()["results"]],
            [("third@example.com", "REVOKED"), ("second@example.com", "EXPIRED"),
             ("first@example.com", "PENDING")],
        )
        for status, expected in (("PENDING", first), ("EXPIRED", second), ("REVOKED", third)):
            with self.subTest(status=status):
                results = self.client.get(invitations_url(self.abc) + f"?status={status}").json()["results"]
                self.assertEqual([i["id"] for i in results], [expected.pk])
        self.assertEqual(self.client.get(invitations_url(self.abc) + "?status=LOST").status_code, 400)

    def test_resend_replaces_the_token_and_restarts_the_expiry(self):
        self.invite()
        old_token = self.token_from_last_email()
        invitation = Invitation.objects.get()
        self.expire(invitation)

        response = self.act(invitation, "resend")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "PENDING")
        invitation.refresh_from_db()
        self.assertGreater(invitation.expires_at, timezone.now() + timedelta(hours=71))
        self.assertEqual(len(mail.outbox), 2)
        new_token = self.token_from_last_email()
        self.assertNotEqual(new_token, old_token)
        self.assertEqual(invitation.token_digest, services.hash_invitation_token(new_token))

        self.client.credentials()
        old = self.client.post(ACCEPT_URL, {"token": old_token}, format="json")
        self.assertEqual(old.json(), {"token": [services.INVITATION_INVALID]})

    def test_revoke_cancels_the_invitation(self):
        self.invite()
        token = self.token_from_last_email()
        invitation = Invitation.objects.get()

        response = self.act(invitation, "revoke")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "REVOKED")
        self.assertIsNotNone(response.json()["revoked_at"])
        self.client.credentials()
        rejected = self.client.post(ACCEPT_URL, {"token": token}, format="json")
        self.assertEqual(rejected.json(), {"token": ["This invitation has been revoked."]})

    def test_accepted_or_revoked_invitations_cannot_be_resent_or_revoked(self):
        self.invite(email="accepted@example.com")
        self.invite(email="revoked@example.com")
        accepted, revoked = Invitation.objects.order_by("pk")
        Invitation.objects.filter(pk=accepted.pk).update(status=InvitationStatus.ACCEPTED)
        Invitation.objects.filter(pk=revoked.pk).update(status=InvitationStatus.REVOKED)

        cases = [
            (accepted, "This invitation has already been accepted."),
            (revoked, "This invitation has been revoked."),
        ]
        for invitation, message in cases:
            for action in ("resend", "revoke"):
                with self.subTest(status=invitation.email, action=action):
                    response = self.act(invitation, action)

                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json(), {"non_field_errors": [message]})
        self.assertEqual(len(mail.outbox), 2)

    def test_agents_and_customers_cannot_manage_invitations(self):
        self.invite()
        invitation = Invitation.objects.get()

        for membership in (self.abc_agent, self.abc_customer):
            with self.subTest(role=membership.role):
                self.authenticate(membership.user)

                self.assertEqual(self.client.get(invitations_url(self.abc)).status_code, 403)
                self.assertEqual(self.act(invitation, "resend").status_code, 403)
                self.assertEqual(self.act(invitation, "revoke").status_code, 403)

        invitation.refresh_from_db()
        self.assertEqual(invitation.status, InvitationStatus.PENDING)
        self.assertEqual(len(mail.outbox), 1)

    def test_invitations_of_another_organisation_cannot_be_managed(self):
        self.authenticate(self.xyz_admin.user)
        self.invite(organization=self.xyz)
        foreign = Invitation.objects.get()
        self.authenticate(self.abc_admin.user)

        self.assertEqual(self.act(foreign, "revoke").status_code, 404)
        self.assertEqual(self.act(foreign, "resend").status_code, 404)
        self.assertEqual(self.act(foreign, "revoke", organization=self.xyz).status_code, 403)
        self.assertEqual(self.client.get(invitations_url(self.abc)).json()["count"], 0)

        foreign.refresh_from_db()
        self.assertEqual(foreign.status, InvitationStatus.PENDING)
        self.assertEqual(len(mail.outbox), 1)


class InvitationThrottlingTests(InvitationTestCase):
    def test_sending_invitations_is_limited_per_admin(self):
        for number in range(10):
            self.assertEqual(self.invite(email=f"person{number}@example.com").status_code, 201)

        # Resending shares the limit; reading doesn't count against it.
        response = self.act(Invitation.objects.first(), "resend")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
        self.assertEqual(self.client.get(invitations_url(self.abc)).status_code, 200)

        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.invite(organization=self.xyz).status_code, 201)

    def test_acceptance_is_limited_per_ip_address(self):
        self.client.credentials()
        for _ in range(10):
            self.assertEqual(self.client.post(ACCEPT_URL, {"token": "x"}, format="json").status_code, 400)

        response = self.client.post(ACCEPT_URL, {"token": "x"}, format="json")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
