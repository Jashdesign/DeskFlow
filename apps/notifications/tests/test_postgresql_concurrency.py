"""
Email outbox and notification idempotency under real concurrent transactions.

Each competing worker runs in its own thread with its own database
connection. SQLite has no SKIP LOCKED, so these tests are skipped there.
"""

import threading
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings

from apps.organizations.models import Membership, MembershipRole, Organization
from apps.organizations.tests.helpers import PASSWORD
from apps.organizations.tests.test_postgresql_concurrency import run_concurrently
from apps.tickets.models import Ticket
from apps.tickets.tests.test_postgresql_concurrency import SAFETY_TIMEOUT_SECONDS, before_all_arrive

from .. import services, tasks
from ..models import EmailDelivery, EmailDeliveryStatus, Notification, NotificationEvent

User = get_user_model()


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OutboxConcurrencyTests(TransactionTestCase):
    def setUp(self):
        organization = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        self.admin = Membership.objects.create(
            user=User.objects.create_user(email="admin@abc.com", password=PASSWORD, first_name="Alice"),
            organization=organization,
            role=MembershipRole.ADMIN,
        )
        customer = Membership.objects.create(
            user=User.objects.create_user(email="customer@abc.com", password=PASSWORD),
            organization=organization,
            role=MembershipRole.CUSTOMER,
        )
        self.ticket = Ticket.objects.create(
            organization=organization, number=1, customer=customer, subject="Cannot log in", description="Help."
        )

    def notify(self):
        with transaction.atomic():
            services.notify(
                [self.admin], ticket=self.ticket, event=NotificationEvent.CUSTOMER_REPLIED, key="comment-1",
                title="New reply on ticket #1", message="A customer replied to ticket #1: Cannot log in",
            )

    def pending_delivery(self):
        """A due delivery that no worker has picked up yet."""
        with mock.patch.object(tasks, "send_email_delivery"):
            self.notify()
        return EmailDelivery.objects.get()

    def test_two_workers_send_one_email_once(self):
        delivery = self.pending_delivery()
        both_started = before_all_arrive(services._claim, 2)

        with mock.patch.object(services, "_claim", both_started):
            outcomes = run_concurrently(lambda: services.deliver(delivery.pk), lambda: services.deliver(delivery.pk))

        results = sorted((result for result, _ in outcomes), key=str)
        self.assertEqual(results, [None, EmailDeliveryStatus.SENT], outcomes)
        delivery.refresh_from_db()
        self.assertEqual((delivery.status, delivery.attempt_count), (EmailDeliveryStatus.SENT, 1))
        self.assertEqual(len(mail.outbox), 1)

    def test_a_worker_skips_an_email_another_worker_has_locked_without_waiting(self):
        delivery = self.pending_delivery()
        locked = threading.Event()
        worker_finished = threading.Event()

        def hold_row_lock():
            try:
                with transaction.atomic():
                    EmailDelivery.objects.select_for_update().get(pk=delivery.pk)
                    locked.set()
                    worker_finished.wait(SAFETY_TIMEOUT_SECONDS)
            finally:
                connection.close()  # this thread's own connection

        holder = threading.Thread(target=hold_row_lock)
        holder.start()
        try:
            self.assertTrue(locked.wait(SAFETY_TIMEOUT_SECONDS), "The lock holder never took its lock.")
            result = services.deliver(delivery.pk)
            # Had the worker waited for the lock, the holder would have given
            # up after the safety timeout and the email would have been sent.
            still_held = holder.is_alive()
        finally:
            worker_finished.set()
            holder.join(SAFETY_TIMEOUT_SECONDS)

        self.assertIsNone(result)
        self.assertTrue(still_held)
        delivery.refresh_from_db()
        self.assertEqual((delivery.status, delivery.attempt_count), (EmailDeliveryStatus.PENDING, 0))
        self.assertEqual(mail.outbox, [])

    def test_the_same_event_recorded_twice_at_once_notifies_once(self):
        both_checked = before_all_arrive(Notification.objects.get_or_create, 2)

        with mock.patch.object(Notification.objects, "get_or_create", both_checked):
            outcomes = run_concurrently(self.notify, self.notify)

        self.assertEqual([result for result, _ in outcomes], [None, None])
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(EmailDelivery.objects.get().status, EmailDeliveryStatus.SENT)
        self.assertEqual(len(mail.outbox), 1)
