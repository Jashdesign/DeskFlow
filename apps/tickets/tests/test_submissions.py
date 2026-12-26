import logging
import re
import time
from datetime import timedelta
from smtplib import SMTPException
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from apps.organizations.models import Membership, MembershipRole
from apps.organizations.services import hash_token
from apps.organizations.tests.helpers import PASSWORD

from .. import services
from ..models import Category, Ticket, TicketEvent, TicketSubmission
from ..services import ACCOUNT_EXISTS, MEMBERSHIP_DEACTIVATED, STAFF_CANNOT_SUBMIT
from .helpers import TicketTestCase, public_url

User = get_user_model()

NEW_PASSWORD = "An0ther-Str0ng-Pass!"
RECEIVED = {"detail": "Check your email to confirm your request."}


@override_settings(ORGANIZATION_PORTAL_URL="https://{slug}.deskflow.test")
class TicketSubmissionTestCase(TicketTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.billing = Category.objects.create(organization=cls.abc, name="Billing")

    def submit(self, email="New.Person@Example.com", organization=None, remote_addr="127.0.0.1", **fields):
        data = {
            "email": email,
            "first_name": "Nina",
            "last_name": "Newman",
            "subject": "Cannot reset my password",
            "description": "The reset email never arrives.",
            **fields,
        }
        # The email is sent on commit, which TestCase never reaches.
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                public_url(organization or self.abc, "ticket-submissions/"), data, format="json", REMOTE_ADDR=remote_addr
            )

    def token_from_last_email(self):
        return re.search(r"/confirm-request/([^/\s]+)/", mail.outbox[-1].body).group(1)

    def confirm(self, token, organization=None, **fields):
        return self.client.post(
            public_url(organization or self.abc, "ticket-submissions/confirm/"),
            {"token": token, **fields},
            format="json",
        )

    def submit_and_get_token(self, **fields):
        self.assertEqual(self.submit(**fields).status_code, 202)
        return self.token_from_last_email()


class TicketSubmissionTests(TicketSubmissionTestCase):
    def test_stores_the_request_and_emails_a_link_but_creates_nothing_else(self):
        users, memberships = User.objects.count(), Membership.objects.count()

        response = self.submit(category=self.billing.pk)

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), RECEIVED)
        submission = TicketSubmission.objects.get()
        self.assertEqual(
            (submission.organization, submission.email, submission.category, submission.confirmed_at),
            (self.abc, "new.person@example.com", self.billing, None),
        )
        self.assertAlmostEqual(
            submission.expires_at, timezone.now() + timedelta(hours=24), delta=timedelta(minutes=1)
        )
        (email,) = mail.outbox
        self.assertEqual(email.to, ["new.person@example.com"])
        self.assertEqual(email.subject, "Confirm your support request to ABC Technologies")
        token = self.token_from_last_email()
        self.assertIn(f"https://{self.abc.slug}.deskflow.test/confirm-request/{token}/", email.body)
        # Only the digest is stored; the token is never in the response.
        self.assertEqual(submission.token_digest, hash_token(token))
        self.assertNotIn(token.encode(), response.content)
        # Nothing the visitor typed is put into the email.
        for typed in ("Nina", "Cannot reset", "reset email"):
            self.assertNotIn(typed, email.body + email.subject)
        self.assertEqual((User.objects.count(), Membership.objects.count()), (users, memberships))
        self.assertFalse(Ticket.objects.exists())

    @mock.patch.object(ScopedRateThrottle, "allow_request", return_value=True)
    def test_invalid_requests_are_rejected(self, allow_request):
        inactive = Category.objects.create(organization=self.abc, name="Old", is_active=False)
        foreign = Category.objects.create(organization=self.xyz, name="XYZ")
        for fields, error_field in (
            ({"email": "not-an-email"}, "email"),
            # Valid, but longer than the 254 characters the column holds.
            ({"email": "a" * 243 + "@example.com"}, "email"),
            ({"subject": ""}, "subject"),
            ({"first_name": ""}, "first_name"),
            ({"category": inactive.pk}, "category"),
            ({"category": foreign.pk}, "category"),
        ):
            with self.subTest(fields=fields):
                response = self.submit(**fields)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), [error_field])
        self.assertFalse(TicketSubmission.objects.exists())
        self.assertEqual(mail.outbox, [])

    # The IP rate limit (5 per hour) is tested separately.
    @mock.patch.object(ScopedRateThrottle, "allow_request", return_value=True)
    def test_at_most_three_open_requests_per_email_and_organisation(self, allow_request):
        for _ in range(3):
            self.submit()
        self.assertEqual(self.submit(email="NEW.person@example.com").json(), RECEIVED)
        # The fourth got the same answer but nothing was stored or sent.
        self.assertEqual(TicketSubmission.objects.count(), 3)
        self.assertEqual(len(mail.outbox), 3)

        # Other addresses and other organisations have their own limit...
        self.assertEqual(self.submit(email="other@example.com").status_code, 202)
        self.assertEqual(self.submit(organization=self.xyz).status_code, 202)
        # ...and expired or confirmed requests no longer count.
        TicketSubmission.objects.filter(pk=TicketSubmission.objects.order_by("pk").first().pk).update(
            expires_at=timezone.now()
        )
        self.submit()
        self.assertEqual(TicketSubmission.objects.filter(organization=self.abc).count(), 5)
        self.assertEqual(len(mail.outbox), 6)

    def test_tokens_and_passwords_never_reach_the_logs(self):
        token = "known-submission-token"
        with (
            mock.patch.object(services.secrets, "token_urlsafe", return_value=token),
            mock.patch("apps.tickets.emails.send_mail", side_effect=SMTPException("down")),
            self.assertLogs("django", level="WARNING") as logs,
        ):
            # Email delivery fails after commit (logged with a traceback),
            # then a confirmation is rejected (logged as a 400).
            self.assertEqual(self.submit().status_code, 202)
            rejected = self.confirm(token, password=NEW_PASSWORD, confirm_password="different")

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(TicketSubmission.objects.get().token_digest, hash_token(token))
        logged = "\n".join(logging.Formatter().format(record) for record in logs.records)
        self.assertIn("SMTPException", logged)
        self.assertIn("Bad Request: /api/v1/public/", logged)
        self.assertNotIn(token, logged)
        self.assertNotIn(NEW_PASSWORD, logged)

    def test_public_endpoint_ignores_tokens_and_unknown_organisations(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer stale-token")
        self.assertEqual(self.submit().status_code, 202)

        self.abc.is_active = False
        self.abc.save()
        self.assertEqual(self.submit().status_code, 404)


class NewAccountConfirmationTests(TicketSubmissionTestCase):
    """Scenario A: the email has no account yet."""

    def test_creates_account_membership_and_ticket(self):
        token = self.submit_and_get_token(category=self.billing.pk)

        response = self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)

        self.assertEqual(response.status_code, 201, response.content)
        user = User.objects.get(email="new.person@example.com")
        self.assertEqual((user.first_name, user.last_name, user.is_active), ("Nina", "Newman", True))
        self.assertTrue(user.check_password(NEW_PASSWORD))
        membership = Membership.objects.get(user=user)
        self.assertEqual((membership.organization, membership.role), (self.abc, MembershipRole.CUSTOMER))
        ticket = Ticket.objects.get()
        self.assertEqual(
            (ticket.customer, ticket.subject, ticket.category, ticket.number),
            (membership, "Cannot reset my password", self.billing, response.json()["number"]),
        )
        self.assertEqual(list(ticket.history.values_list("event", flat=True)), [TicketEvent.CREATED])
        submission = TicketSubmission.objects.get()
        self.assertEqual(submission.ticket, ticket)
        self.assertIsNotNone(submission.confirmed_at)
        self.assertNotIn(NEW_PASSWORD.encode(), response.content)
        # The new customer can log in and see the ticket.
        login = self.client.post(
            "/api/v1/auth/login/", {"email": user.email, "password": NEW_PASSWORD}, format="json"
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        self.assertEqual(self.client.get(public_url(self.abc, "tickets/")).json()["count"], 1)

    def test_links_work_once_and_only_within_their_organisation_and_lifetime(self):
        token = self.submit_and_get_token()
        passwords = {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}

        self.assertEqual(
            self.confirm(token, organization=self.xyz, **passwords).json(),
            {"token": ["This confirmation link is invalid."]},
        )
        self.assertEqual(
            self.confirm("made-up-token", **passwords).json(), {"token": ["This confirmation link is invalid."]}
        )
        self.assertEqual(self.confirm(token, **passwords).status_code, 201)
        self.client.credentials()
        self.assertEqual(
            self.confirm(token, **passwords).json(), {"token": ["This request has already been confirmed."]}
        )

        expired_token = self.submit_and_get_token(email="late@example.com")
        TicketSubmission.objects.filter(email="late@example.com").update(expires_at=timezone.now())
        self.assertEqual(
            self.confirm(expired_token, **passwords).json(), {"token": ["This confirmation link has expired."]}
        )
        self.assertFalse(User.objects.filter(email="late@example.com").exists())
        self.assertEqual(Ticket.objects.count(), 1)

    def test_a_link_can_be_checked_without_confirming_it(self):
        token = self.submit_and_get_token()

        def check(organization=None):
            return self.client.post(
                public_url(organization or self.abc, "ticket-submissions/check/"), {"token": token}, format="json"
            )

        self.assertEqual(check().status_code, 204)
        self.assertEqual(Ticket.objects.count(), 0)
        self.assertEqual(check(self.xyz).json(), {"token": ["This confirmation link is invalid."]})

        self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)
        response = check()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"token": ["This request has already been confirmed."]})

    def test_password_is_required_and_validated(self):
        token = self.submit_and_get_token()

        self.assertEqual(set(self.confirm(token).json()), {"password", "confirm_password"})
        self.assertEqual(
            self.confirm(token, password=NEW_PASSWORD, confirm_password="different").json(),
            {"confirm_password": ["Passwords do not match."]},
        )
        weak = self.confirm(token, password="12345678", confirm_password="12345678")
        self.assertEqual(list(weak.json()), ["password"])
        similar = self.confirm(token, password="new.person1", confirm_password="new.person1")
        self.assertEqual(list(similar.json()), ["password"])
        self.assertFalse(User.objects.filter(email="new.person@example.com").exists())
        self.assertFalse(Ticket.objects.exists())

    def test_category_deactivated_since_the_request_is_dropped(self):
        token = self.submit_and_get_token(category=self.billing.pk)
        self.billing.is_active = False
        self.billing.save()

        self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)

        self.assertIsNone(Ticket.objects.get().category)


class ExistingAccountConfirmationTests(TicketSubmissionTestCase):
    """Scenarios B to E: the email already has an account."""

    def test_anonymous_confirmation_requires_logging_in(self):
        token = self.submit_and_get_token(email="customer@abc.com")

        response = self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"non_field_errors": [ACCOUNT_EXISTS]})
        user = self.abc_customer.user
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(Ticket.objects.exists())
        self.assertIsNone(TicketSubmission.objects.get().confirmed_at)

    def test_logged_in_owner_confirms_with_their_existing_or_new_membership(self):
        # Carol is already an ABC customer; she becomes an XYZ customer too.
        for organization in (self.abc, self.xyz):
            with self.subTest(organization=organization.name):
                token = self.submit_and_get_token(email="Customer@ABC.com", organization=organization)
                self.authenticate(self.abc_customer.user)

                response = self.confirm(token, organization=organization)

                self.assertEqual(response.status_code, 201, response.content)
                ticket = Ticket.objects.get(organization=organization)
                self.assertEqual(ticket.customer.user, self.abc_customer.user)
                self.client.credentials()
        self.assertEqual(
            sorted(Membership.objects.filter(user=self.abc_customer.user).values_list("organization__name", "role")),
            [("ABC Technologies", "CUSTOMER"), ("XYZ Solutions", "CUSTOMER")],
        )
        self.assertEqual(User.objects.filter(email="customer@abc.com").count(), 1)

    def test_staff_and_deactivated_memberships_are_refused(self):
        dave = self.add_member(self.abc, "dave@abc.com", MembershipRole.CUSTOMER, is_active=False)
        for member, message in ((self.abc_agent, STAFF_CANNOT_SUBMIT), (dave, MEMBERSHIP_DEACTIVATED)):
            with self.subTest(email=member.user.email):
                token = self.submit_and_get_token(email=member.user.email)
                self.authenticate(member.user)

                response = self.confirm(token)

                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json(), {"detail": message})
        dave.refresh_from_db()
        self.assertFalse(dave.is_active)
        self.assertEqual(Membership.objects.get(pk=self.abc_agent.pk).role, MembershipRole.AGENT)
        self.assertFalse(Ticket.objects.exists())

    def test_a_token_for_another_email_is_refused(self):
        token = self.submit_and_get_token(email="customer@abc.com")
        self.authenticate(self.abc_agent.user)

        response = self.confirm(token)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "This request was made with a different email address."})
        self.assertIsNone(TicketSubmission.objects.get().confirmed_at)

    def test_inactive_accounts_are_never_activated(self):
        inactive = User.objects.create_user(email="sleeping@example.com", password=PASSWORD, is_active=False)
        token = self.submit_and_get_token(email="sleeping@example.com")

        anonymous = self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)
        with self.assertLogs("rest_framework_simplejwt", "WARNING"):
            self.authenticate(inactive)
        with_token = self.confirm(token)

        self.assertEqual(anonymous.json(), {"non_field_errors": [ACCOUNT_EXISTS]})
        self.assertEqual(with_token.status_code, 401)
        inactive.refresh_from_db()
        self.assertFalse(inactive.is_active)
        self.assertTrue(inactive.check_password(PASSWORD))
        self.assertFalse(Membership.objects.filter(user=inactive).exists())

    def test_an_invalid_jwt_is_rejected_rather_than_treated_as_anonymous(self):
        token = self.submit_and_get_token()
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid")

        response = self.confirm(token, password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)

        self.assertEqual(response.status_code, 401)
        self.assertFalse(User.objects.filter(email="new.person@example.com").exists())


class TicketRateLimitTests(TicketSubmissionTestCase):
    def assertThrottledAfter(self, limit, send):
        for attempt in range(1, limit + 1):
            self.assertNotEqual(send().status_code, 429, f"throttled early, at request {attempt}")
        self.assertEqual(send().status_code, 429)

    def test_submissions_are_limited_per_ip_address(self):
        self.assertThrottledAfter(5, lambda: self.submit(email="bad"))

        self.assertEqual(self.submit(email="bad", remote_addr="198.51.100.7").status_code, 400)
        an_hour_later = time.time() + 3601
        with mock.patch.object(ScopedRateThrottle, "timer", return_value=an_hour_later):
            self.assertEqual(self.submit().status_code, 202)

    def test_confirmations_are_limited_separately(self):
        self.assertThrottledAfter(10, lambda: self.confirm("wrong"))
        # Failed confirmations don't block new requests.
        self.assertEqual(self.submit().status_code, 202)

    def test_ticket_creation_is_limited_per_user(self):
        self.authenticate(self.abc_customer.user)
        data = {"subject": "Spam", "description": "Spam"}

        self.assertThrottledAfter(20, lambda: self.client.post(public_url(self.abc, "tickets/"), data, format="json"))

        self.authenticate(self.add_member(self.abc, "dave@abc.com", MembershipRole.CUSTOMER).user)
        self.assertEqual(self.client.post(public_url(self.abc, "tickets/"), data, format="json").status_code, 201)
