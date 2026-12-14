"""
Concurrency and rollback checks that need real PostgreSQL transactions.

The competing operations run in separate threads. Each thread has its own
database connection, so each operation is its own transaction, as with
simultaneous requests. SQLite ignores SELECT ... FOR UPDATE, so these tests
are skipped there.
"""

import re
import threading
import time
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import DatabaseError, connection
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE

from .. import services
from ..models import Invitation, InvitationStatus, Membership, MembershipRole, Organization
from .helpers import PASSWORD

User = get_user_model()

NEW_PASSWORD = "An0ther-Str0ng-Pass!"
# Long enough that the competing thread is certainly waiting while the first
# one is still inside its transaction.
HOLD_SECONDS = 0.5


def run_concurrently(*operations):
    """
    Start every operation in its own thread at the same moment.
    Returns (result or raised exception, seconds taken) per operation.
    """
    barrier = threading.Barrier(len(operations))
    outcomes = [None] * len(operations)

    def run(index, operation):
        barrier.wait()
        started = time.monotonic()
        try:
            result = operation()
        except Exception as exc:
            result = exc
        finally:
            connection.close()  # this thread's own connection
        outcomes[index] = (result, time.monotonic() - started)

    threads = [threading.Thread(target=run, args=item) for item in enumerate(operations)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return outcomes


def hold_transaction_after(function):
    """
    Wrap a service step: once it succeeds, keep the surrounding transaction
    open for HOLD_SECONDS. ``wrapper.passed`` counts the successful calls.
    """

    def wrapper(*args, **kwargs):
        result = function(*args, **kwargs)
        wrapper.passed.append(True)
        time.sleep(HOLD_SECONDS)
        return result

    wrapper.passed = []
    return wrapper


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
)
class PostgreSQLConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        self.admin = self.add_member("admin@abc.com", MembershipRole.ADMIN)

    def add_member(self, email, role):
        user = User.objects.create_user(email=email, password=PASSWORD)
        return Membership.objects.create(user=user, organization=self.organization, role=role)

    def invite(self, email="new.agent@example.com"):
        return services.invite_employee(
            organization=self.organization,
            email=email,
            role=MembershipRole.AGENT,
            invited_by=self.admin.user,
        )

    def test_simultaneous_acceptance_requests_create_one_account_and_membership(self):
        self.invite()
        token = re.search(r"/accept-invitation/([^/\s]+)/", mail.outbox[-1].body).group(1)
        data = {
            "token": token,
            "first_name": "Nina",
            "last_name": "Newman",
            "password": NEW_PASSWORD,
            "confirm_password": NEW_PASSWORD,
        }

        def accept():
            return APIClient().post("/api/v1/invitations/accept/", data, format="json")

        hold = hold_transaction_after(services._accept)
        with mock.patch.object(services, "_accept", hold):
            outcomes = run_concurrently(accept, accept)

        self.assertEqual(sorted(response.status_code for response, _ in outcomes), [201, 400])
        rejected, waited = next(outcome for outcome in outcomes if outcome[0].status_code == 400)
        # Both requests passed validation; the loser waited for the row lock
        # and its re-check then found the invitation accepted.
        self.assertEqual(rejected.json(), {"token": ["This invitation has already been used."]})
        self.assertGreaterEqual(waited, HOLD_SECONDS * 0.8)
        self.assertEqual(len(hold.passed), 1)
        self.assertEqual(User.objects.filter(email="new.agent@example.com").count(), 1)
        self.assertEqual(Membership.objects.filter(user__email="new.agent@example.com").count(), 1)
        self.assertEqual(Invitation.objects.get().status, InvitationStatus.ACCEPTED)

    def test_two_admins_removing_each_other_at_once_leave_one_active_admin(self):
        second_admin = self.add_member("second@abc.com", MembershipRole.ADMIN)

        hold = hold_transaction_after(services._ensure_not_last_active_admin)
        with mock.patch.object(services, "_ensure_not_last_active_admin", hold):
            outcomes = run_concurrently(
                lambda: services.change_membership_role(second_admin, MembershipRole.AGENT),
                lambda: services.deactivate_membership(self.admin),
            )

        failures = [outcome for outcome in outcomes if isinstance(outcome[0], Exception)]
        self.assertEqual(len(failures), 1, outcomes)
        error, waited = failures[0]
        self.assertIsInstance(error, services.LastActiveAdminError)
        # The loser was blocked on the organisation lock until the winner committed.
        self.assertGreaterEqual(waited, HOLD_SECONDS * 0.8)
        self.assertEqual(len(hold.passed), 1)
        active_admins = Membership.objects.filter(
            organization=self.organization, role=MembershipRole.ADMIN, is_active=True
        )
        self.assertEqual(active_admins.count(), 1)

    def test_simultaneous_invitations_to_one_email_create_one(self):
        hold = hold_transaction_after(services._ensure_can_invite)
        with mock.patch.object(services, "_ensure_can_invite", hold):
            outcomes = run_concurrently(self.invite, self.invite)

        # Both passed the application check, so only the partial unique
        # index stopped the second insert.
        self.assertEqual(len(hold.passed), 2)
        errors = [result for result, _ in outcomes if isinstance(result, Exception)]
        self.assertEqual(len(errors), 1, outcomes)
        self.assertIsInstance(errors[0], services.InvitationError)
        self.assertEqual(str(errors[0]), services.PENDING_INVITATION_EXISTS)
        self.assertEqual(Invitation.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_acceptance_rolls_back_every_write(self):
        self.invite()
        token = re.search(r"/accept-invitation/([^/\s]+)/", mail.outbox[-1].body).group(1)

        def fail_after_account_and_membership(*args, **kwargs):
            # Inside the transaction, both rows already exist at this point.
            self.assertTrue(Membership.objects.filter(user__email="new.agent@example.com").exists())
            raise DatabaseError("simulated failure")

        with (
            mock.patch.object(Invitation, "save", side_effect=fail_after_account_and_membership),
            self.assertRaises(DatabaseError),
        ):
            services.accept_invitation_with_new_account(
                token, first_name="Nina", last_name="Newman", password=NEW_PASSWORD
            )

        self.assertFalse(User.objects.filter(email="new.agent@example.com").exists())
        self.assertFalse(Membership.objects.filter(user__email="new.agent@example.com").exists())
        invitation = Invitation.objects.get()
        self.assertEqual((invitation.status, invitation.accepted_at), (InvitationStatus.PENDING, None))

        # Nothing was half-applied, so the same link still works.
        services.accept_invitation_with_new_account(
            token, first_name="Nina", last_name="Newman", password=NEW_PASSWORD
        )
        self.assertTrue(Membership.objects.filter(user__email="new.agent@example.com").exists())
