"""
Ticket numbers, onboarding and category names under real concurrent
transactions.

Each competing request runs in its own thread with its own database
connection. SQLite ignores SELECT ... FOR UPDATE, so these tests are skipped
there.
"""

import re
import threading
from functools import partial
from types import SimpleNamespace
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import DatabaseError, connection, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE
from apps.organizations import services as organization_services
from apps.organizations.models import Membership, MembershipRole, Organization
from apps.organizations.tests.helpers import PASSWORD
from apps.organizations.tests.test_postgresql_concurrency import (
    HOLD_SECONDS,
    NEW_PASSWORD,
    hold_transaction_after,
    run_concurrently,
)

from .. import services
from ..models import Category, Ticket, TicketSubmission
from ..serializers import CATEGORY_NAME_TAKEN, CategorySerializer

User = get_user_model()

# Only bounds how long a broken test can hang; never decides the outcome.
SAFETY_TIMEOUT_SECONDS = 30


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TicketNumberConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.abc_customer = self.add_customer("ABC Technologies", "customer@abc.com")
        self.xyz_customer = self.add_customer("XYZ Solutions", "customer@xyz.com")

    def add_customer(self, organization_name, email):
        organization = Organization.objects.create(name=organization_name, email=email)
        user = User.objects.create_user(email=email, password=PASSWORD)
        return Membership.objects.create(user=user, organization=organization, role=MembershipRole.CUSTOMER)

    def create_ticket(self, customer, allocate=services.allocate_ticket_number):
        with transaction.atomic():
            number = allocate(customer.organization)
            return Ticket.objects.create(
                organization=customer.organization,
                number=number,
                customer=customer,
                subject="Cannot log in",
                description="The login page keeps reloading.",
            )

    def create_ticket_while_locked(self, locked_organization, customer):
        """
        Lock ``locked_organization``'s row in another transaction, then create
        a ticket for ``customer`` in this thread.

        The lock holder asks PostgreSQL (pg_blocking_pids) whether it is
        blocking this thread's request. It keeps its lock until the request
        has committed, or releases it as soon as it sees the request waiting
        for it, so the outcome never depends on timing.
        """
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid()")
            request_pid = cursor.fetchone()[0]
        observed = SimpleNamespace(holder_pid=None, blocked_by=[], lock_held_until_commit=False)
        locked = threading.Event()
        request_finished = threading.Event()

        def hold_lock():
            try:
                with transaction.atomic(), connection.cursor() as cursor:
                    services.allocate_ticket_number(locked_organization)
                    cursor.execute("SELECT pg_backend_pid()")
                    observed.holder_pid = cursor.fetchone()[0]
                    locked.set()
                    while not request_finished.is_set():
                        cursor.execute("SELECT pg_blocking_pids(%s)", [request_pid])
                        observed.blocked_by = cursor.fetchone()[0]
                        if observed.blocked_by:
                            break
                        request_finished.wait(0.01)
            finally:
                connection.close()  # this thread's own connection

        holder = threading.Thread(target=hold_lock)
        holder.start()
        try:
            self.assertTrue(locked.wait(SAFETY_TIMEOUT_SECONDS), "The lock holder never took its lock.")
            observed.ticket = self.create_ticket(customer)
            # The holder only stops early if it saw this request waiting for it.
            observed.lock_held_until_commit = holder.is_alive() and not observed.blocked_by
        finally:
            request_finished.set()
            holder.join(SAFETY_TIMEOUT_SECONDS)
        return observed

    def test_simultaneous_tickets_get_consecutive_unique_numbers(self):
        # Holds each transaction open after the number is read and before the
        # ticket is inserted: without the row lock, the competing requests
        # would all read the same highest number.
        allocate = hold_transaction_after(services.allocate_ticket_number)
        create_ticket = partial(self.create_ticket, self.abc_customer, allocate=allocate)

        outcomes = run_concurrently(create_ticket, create_ticket, create_ticket)

        tickets = [result for result, _ in outcomes]
        for ticket in tickets:
            self.assertIsInstance(ticket, Ticket, outcomes)
        self.assertEqual(sorted(ticket.number for ticket in tickets), [1, 2, 3])
        # The requests took turns: the last one waited for the two before it.
        slowest = max(seconds for _, seconds in outcomes)
        self.assertGreaterEqual(slowest, 3 * HOLD_SECONDS * 0.8)
        self.assertEqual(Ticket.objects.count(), 3)

    def test_organisations_do_not_wait_for_each_other(self):
        observed = self.create_ticket_while_locked(self.abc_customer.organization, self.xyz_customer)

        self.assertEqual(observed.blocked_by, [])
        self.assertTrue(observed.lock_held_until_commit, "XYZ's ticket must commit while ABC's lock is held.")
        self.assertEqual(observed.ticket.number, 1)

    def test_same_organisation_waits_for_the_lock_holder(self):
        # Shows that the observation above detects real waiting, so the
        # cross-organisation test can't pass by accident.
        observed = self.create_ticket_while_locked(self.abc_customer.organization, self.abc_customer)

        self.assertEqual(observed.blocked_by, [observed.holder_pid])
        self.assertFalse(observed.lock_held_until_commit)
        self.assertEqual(observed.ticket.number, 1)


def after_all_arrive(function, parties, *, when=lambda *args, **kwargs: True):
    """
    Wrap ``function`` so that each of ``parties`` threads, after calling it
    (and if ``when`` matches the call), waits until all of them have done so.
    This guarantees that every competing request passed the wrapped step
    before any of them went further, without depending on timing.
    """
    barrier = threading.Barrier(parties, timeout=SAFETY_TIMEOUT_SECONDS)

    def wrapper(*args, **kwargs):
        result = function(*args, **kwargs)
        if when(*args, **kwargs):
            barrier.wait()
        return result

    return wrapper


def before_all_arrive(function, parties):
    """Like after_all_arrive, but every thread waits before calling ``function``."""
    barrier = threading.Barrier(parties, timeout=SAFETY_TIMEOUT_SECONDS)

    def wrapper(*args, **kwargs):
        barrier.wait()
        return function(*args, **kwargs)

    return wrapper


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
)
class OnboardingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        admin_user = User.objects.create_user(email="admin@abc.com", password=PASSWORD)
        self.admin = Membership.objects.create(
            user=admin_user, organization=self.organization, role=MembershipRole.ADMIN
        )

    def request_ticket(self, email="nina@example.com"):
        services.submit_ticket_request(
            organization=self.organization,
            email=email,
            first_name="Nina",
            last_name="Newman",
            subject="Cannot log in",
            description="The login page keeps reloading.",
        )
        return re.search(r"/confirm-request/([^/\s]+)/", mail.outbox[-1].body).group(1)

    def confirm(self, token):
        return APIClient().post(
            f"/api/v1/public/{self.organization.slug}/ticket-submissions/confirm/",
            {"token": token, "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
            format="json",
        )

    def test_one_link_confirmed_twice_at_once_creates_one_ticket(self):
        token = self.request_ticket()
        # Both requests pass the unlocked validation before either saves, so
        # only the re-check under the row lock can stop the second one.
        both_validated = after_all_arrive(
            services.get_open_submission, 2, when=lambda *args, lock=False: not lock
        )

        with mock.patch.object(services, "get_open_submission", both_validated):
            outcomes = run_concurrently(lambda: self.confirm(token), lambda: self.confirm(token))

        responses = sorted((result for result, _ in outcomes), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [201, 400])
        self.assertEqual(responses[1].json(), {"token": ["This request has already been confirmed."]})
        self.assertEqual(Ticket.objects.count(), 1)
        self.assertEqual(User.objects.filter(email="nina@example.com").count(), 1)
        self.assertEqual(Membership.objects.filter(user__email="nina@example.com").count(), 1)

    def test_two_requests_from_one_new_email_create_one_account(self):
        first, second = self.request_ticket(), self.request_ticket()
        # Both pass every "no account yet" check, then insert the same email:
        # the unique constraint decides, and the loser gets a clean 400.
        both_checked = before_all_arrive(User.objects.create_user, 2)

        with mock.patch.object(User.objects, "create_user", both_checked):
            outcomes = run_concurrently(lambda: self.confirm(first), lambda: self.confirm(second))

        responses = sorted((result for result, _ in outcomes), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [201, 400])
        self.assertEqual(responses[1].json(), {"non_field_errors": [services.ACCOUNT_EXISTS]})
        self.assertEqual(User.objects.filter(email="nina@example.com").count(), 1)
        self.assertEqual(Membership.objects.filter(user__email="nina@example.com").count(), 1)
        self.assertEqual(Ticket.objects.count(), 1)
        self.assertEqual(TicketSubmission.objects.filter(confirmed_at__isnull=True).count(), 1)

    def test_confirmation_racing_a_company_registration_for_the_same_email(self):
        token = self.request_ticket()
        both_checked = before_all_arrive(User.objects.create_user, 2)

        def register():
            return organization_services.register_company(
                company_name="Nina's Shop",
                company_email="shop@example.com",
                admin_first_name="Nina",
                admin_last_name="Newman",
                admin_email="nina@example.com",
                password=NEW_PASSWORD,
            )

        with mock.patch.object(User.objects, "create_user", both_checked):
            outcomes = run_concurrently(lambda: self.confirm(token), register)

        confirmation, registration = (result for result, _ in outcomes)
        # Exactly one of them gets the email address; the other fails cleanly.
        if confirmation.status_code == 201:
            self.assertIsInstance(registration, organization_services.EmailAlreadyRegistered)
        else:
            self.assertEqual(confirmation.json(), {"non_field_errors": [services.ACCOUNT_EXISTS]})
            self.assertIsInstance(registration, Membership)
        self.assertEqual(User.objects.filter(email="nina@example.com").count(), 1)

    def test_confirmation_racing_an_invitation_acceptance_for_the_same_email(self):
        token = self.request_ticket()
        organization_services.invite_employee(
            organization=self.organization, email="nina@example.com", role=MembershipRole.AGENT,
            invited_by=self.admin.user,
        )
        invitation_token = re.search(r"/accept-invitation/([^/\s]+)/", mail.outbox[-1].body).group(1)
        both_checked = before_all_arrive(User.objects.create_user, 2)

        def accept_invitation():
            return organization_services.accept_invitation_with_new_account(
                invitation_token, first_name="Nina", last_name="Newman", password=NEW_PASSWORD
            )

        with mock.patch.object(User.objects, "create_user", both_checked):
            outcomes = run_concurrently(lambda: self.confirm(token), accept_invitation)

        confirmation, acceptance = (result for result, _ in outcomes)
        if confirmation.status_code == 201:
            self.assertIsInstance(acceptance, organization_services.InvitationError)
        else:
            self.assertEqual(confirmation.json(), {"non_field_errors": [services.ACCOUNT_EXISTS]})
            self.assertIsInstance(acceptance, Membership)
        self.assertEqual(User.objects.filter(email="nina@example.com").count(), 1)
        self.assertEqual(Membership.objects.filter(user__email="nina@example.com").count(), 1)

    def test_one_users_simultaneous_first_tickets_share_one_membership(self):
        user = User.objects.create_user(email="eve@example.com", password=PASSWORD)
        token = AccessToken.for_user(user)

        def open_ticket():
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            return client.post(
                f"/api/v1/public/{self.organization.slug}/tickets/",
                {"subject": "Help", "description": "Please help."},
                format="json",
            )

        all_started = before_all_arrive(services.create_customer_ticket, 3)
        with mock.patch.object(services, "create_customer_ticket", all_started):
            outcomes = run_concurrently(open_ticket, open_ticket, open_ticket)

        self.assertEqual([result.status_code for result, _ in outcomes], [201, 201, 201])
        membership = Membership.objects.get(user=user)
        self.assertEqual(membership.role, MembershipRole.CUSTOMER)
        self.assertEqual(sorted(Ticket.objects.values_list("number", flat=True)), [1, 2, 3])
        self.assertEqual(set(Ticket.objects.values_list("customer", flat=True)), {membership.pk})

    def test_failed_confirmation_rolls_back_the_account_and_membership(self):
        token = self.request_ticket()

        def fail_after_account_membership_and_ticket(*args, **kwargs):
            # Inside the transaction, all three exist at this point.
            self.assertTrue(Membership.objects.filter(user__email="nina@example.com").exists())
            self.assertTrue(Ticket.objects.exists())
            raise DatabaseError("simulated failure")

        with (
            mock.patch.object(TicketSubmission, "save", side_effect=fail_after_account_membership_and_ticket),
            self.assertRaises(DatabaseError),
        ):
            services.confirm_ticket_request(organization=self.organization, token=token, password=NEW_PASSWORD)

        self.assertFalse(User.objects.filter(email="nina@example.com").exists())
        self.assertFalse(Membership.objects.filter(user__email="nina@example.com").exists())
        self.assertFalse(Ticket.objects.exists())
        self.assertIsNone(TicketSubmission.objects.get().confirmed_at)
        # Nothing was half-applied, so the same link still works.
        self.assertEqual(self.confirm(token).status_code, 201)

    def test_simultaneous_requests_cannot_exceed_the_open_request_limit(self):
        self.request_ticket()
        self.request_ticket()
        emails_sent = len(mail.outbox)

        def submit():
            return APIClient().post(
                f"/api/v1/public/{self.organization.slug}/ticket-submissions/",
                {"email": "nina@example.com", "first_name": "Nina", "last_name": "Newman",
                 "subject": "Again", "description": "Again."},
                format="json",
            )

        # All three reach the limit check together; without the organisation
        # lock each would count two open requests and add one.
        all_started = before_all_arrive(services.submit_ticket_request, 3)
        with mock.patch.object(services, "submit_ticket_request", all_started):
            outcomes = run_concurrently(submit, submit, submit)

        self.assertEqual([result.status_code for result, _ in outcomes], [202, 202, 202])
        self.assertEqual(TicketSubmission.objects.filter(email="nina@example.com").count(), 3)
        self.assertEqual(len(mail.outbox), emails_sent + 1)

    def test_simultaneous_categories_with_one_name_create_one(self):
        both_validated = after_all_arrive(CategorySerializer.validate_name, 2)
        token = AccessToken.for_user(self.admin.user)

        def create(name):
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            return client.post(
                f"/api/v1/organizations/{self.organization.slug}/categories/", {"name": name}, format="json"
            )

        with mock.patch.object(CategorySerializer, "validate_name", both_validated):
            outcomes = run_concurrently(lambda: create("Billing"), lambda: create("BILLING"))

        responses = sorted((result for result, _ in outcomes), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [201, 400])
        self.assertEqual(responses[1].json(), {"name": [CATEGORY_NAME_TAKEN]})
        self.assertEqual(Category.objects.count(), 1)
