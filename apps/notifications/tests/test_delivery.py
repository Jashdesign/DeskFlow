from datetime import timedelta
from smtplib import SMTPRecipientsRefused, SMTPServerDisconnected
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from .. import services, tasks
from ..models import EmailDelivery, EmailDeliveryStatus, Notification, NotificationEvent
from .helpers import NotificationTestCase

User = get_user_model()
LOGGER = services.__name__


class DeliveryTestCase(NotificationTestCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.create_ticket()

    def notify_admin(self, *others):
        """Notify Alice (and ``others``) about a reply; returns Alice's EmailDelivery."""
        services.notify(
            [self.abc_admin, *others], ticket=self.ticket, event=NotificationEvent.CUSTOMER_REPLIED, key="comment-1",
            title="New reply on ticket #1", message="Carol Customer replied to ticket #1: Cannot log in",
        )
        return EmailDelivery.objects.get(notification__recipient=self.abc_admin)

    def make_due(self, delivery):
        EmailDelivery.objects.filter(pk=delivery.pk).update(next_attempt_at=timezone.now() - timedelta(seconds=1))

    def assertDelivery(self, delivery, status, attempts):
        delivery.refresh_from_db()
        self.assertEqual((delivery.status, delivery.attempt_count), (status, attempts))
        return delivery


class EmailDeliveryTests(DeliveryTestCase):
    def test_email_is_queued_only_after_the_transaction_commits(self):
        with self.captureOnCommitCallbacks() as callbacks:
            delivery = self.notify_admin()
            self.assertEqual(delivery.status, EmailDeliveryStatus.PENDING)
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(mail.outbox, [])

        callbacks[0]()

        delivery = self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 1)
        self.assertIsNotNone(delivery.sent_at)
        self.assertEqual((delivery.next_attempt_at, delivery.last_error), (None, ""))
        (email,) = mail.outbox
        self.assertEqual(email.to, ["admin@abc.com"])
        self.assertEqual(email.subject, "ABC Technologies: New reply on ticket #1")
        self.assertIn("Carol Customer replied to ticket #1: Cannot log in", email.body)
        self.assertIn("email notifications are on for your ABC Technologies account", email.body)

    def test_a_rolled_back_event_leaves_no_notification_or_email(self):
        with self.captureOnCommitCallbacks(execute=True), self.assertRaises(RuntimeError), transaction.atomic():
            self.notify_admin()
            raise RuntimeError("The ticket change failed.")

        self.assertFalse(Notification.objects.exists())
        self.assertFalse(EmailDelivery.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_transient_failures_are_retried_with_growing_delays(self):
        disconnected = SMTPServerDisconnected("Connection unexpectedly closed")
        with mock.patch.object(services, "send_mail", side_effect=disconnected), self.assertLogs(LOGGER) as logs:
            with self.captureOnCommitCallbacks(execute=True):
                delivery = self.notify_admin()
            delivery = self.assertDelivery(delivery, EmailDeliveryStatus.PENDING, 1)
            self.assertEqual(delivery.last_error, "SMTPServerDisconnected: Connection unexpectedly closed")
            self.assertAlmostEqual(
                delivery.next_attempt_at, timezone.now() + timedelta(minutes=1), delta=timedelta(seconds=10)
            )
            # Not due yet, so the outbox task leaves it alone.
            self.assertEqual(services.process_email_outbox(), 0)

            self.make_due(delivery)
            self.assertEqual(services.process_email_outbox(), 1)
            delivery = self.assertDelivery(delivery, EmailDeliveryStatus.PENDING, 2)
            self.assertAlmostEqual(
                delivery.next_attempt_at, timezone.now() + timedelta(minutes=2), delta=timedelta(seconds=10)
            )

        self.make_due(delivery)
        services.process_email_outbox()
        self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 3)
        self.assertEqual(len(mail.outbox), 1)
        logged = "\n".join(logs.output)
        self.assertIn(f"Email delivery {delivery.pk} attempt 1 failed (SMTPServerDisconnected)", logged)
        for private in ("admin@abc.com", "Cannot log in", "Carol"):
            self.assertNotIn(private, logged)

    def test_gives_up_after_five_attempts_and_keeps_the_record(self):
        unreachable = OSError("Network is unreachable")
        with mock.patch.object(services, "send_mail", side_effect=unreachable), self.assertLogs(LOGGER) as logs:
            with self.captureOnCommitCallbacks(execute=True):
                delivery = self.notify_admin()
            for _ in range(4):
                self.make_due(delivery)
                services.process_email_outbox()

        delivery = self.assertDelivery(delivery, EmailDeliveryStatus.FAILED, 5)
        self.assertEqual((delivery.next_attempt_at, delivery.last_error), (None, "OSError: Network is unreachable"))
        self.assertIn(f"Email delivery {delivery.pk} failed after 5 attempt(s) (OSError); giving up.", logs.output[-1])
        self.assertEqual(services.process_email_outbox(), 0)
        self.assertTrue(Notification.objects.filter(pk=delivery.notification_id).exists())

    def test_a_refused_recipient_is_not_retried(self):
        refused = SMTPRecipientsRefused({"admin@abc.com": (550, b"No such user")})
        with mock.patch.object(services, "send_mail", side_effect=refused), self.assertLogs(LOGGER, "ERROR") as logs:
            with self.captureOnCommitCallbacks(execute=True):
                delivery = self.notify_admin()

        delivery = self.assertDelivery(delivery, EmailDeliveryStatus.FAILED, 1)
        self.assertTrue(delivery.last_error.startswith("SMTPRecipientsRefused"))
        self.assertNotIn("admin@abc.com", "\n".join(logs.output))

    def test_recipient_deactivated_before_sending_gets_no_email(self):
        with mock.patch.object(tasks, "send_email_delivery"), self.captureOnCommitCallbacks(execute=True):
            delivery = self.notify_admin()
        self.abc_admin.is_active = False
        self.abc_admin.save()

        services.process_email_outbox()

        delivery = self.assertDelivery(delivery, EmailDeliveryStatus.FAILED, 1)
        self.assertEqual(delivery.last_error, "The recipient's membership or account is inactive.")
        self.assertEqual(mail.outbox, [])


class OutboxRecoveryTests(DeliveryTestCase):
    def test_emails_that_could_not_be_queued_are_sent_by_the_outbox_task(self):
        with mock.patch.object(tasks, "send_email_delivery") as task, self.assertLogs(LOGGER, "WARNING") as logs:
            task.delay.side_effect = OperationalError("Error 111 connecting to redis:6379. Connection refused.")
            with self.captureOnCommitCallbacks(execute=True):
                delivery = self.notify_admin(self.abc_admin2)

        # One failed attempt is enough: the request doesn't wait on Redis once per email.
        self.assertEqual(task.delay.call_count, 1)
        deliveries = list(EmailDelivery.objects.order_by("pk").values_list("pk", flat=True))
        self.assertIn(f"Could not queue email deliveries {deliveries}; the outbox task will send them.", logs.output[0])
        self.assertEqual(
            set(EmailDelivery.objects.values_list("status", "attempt_count")), {(EmailDeliveryStatus.PENDING, 0)}
        )
        self.assertEqual(mail.outbox, [])

        tasks.process_email_outbox.delay()

        self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 1)
        self.assertEqual(sorted(email.to[0] for email in mail.outbox), ["admin@abc.com", "second.admin@abc.com"])

    def test_an_email_whose_worker_died_is_sent_again_once_its_lease_runs_out(self):
        with mock.patch.object(tasks, "send_email_delivery"), self.captureOnCommitCallbacks(execute=True):
            delivery = self.notify_admin()
        # A worker claims it and dies before recording the result.
        dead_worker_claim = services._claim(delivery.pk)
        self.assertDelivery(delivery, EmailDeliveryStatus.SENDING, 1)
        self.assertEqual(services.process_email_outbox(), 0)

        self.make_due(delivery)
        self.assertEqual(services.process_email_outbox(), 1)
        self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 2)

        # If the first worker still finishes later, it can't overwrite the newer attempt.
        services._finish(dead_worker_claim, EmailDeliveryStatus.FAILED, "Too late.")
        self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 2)
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_emails_can_be_sent_again_without_a_new_notification(self):
        refused = SMTPRecipientsRefused({"admin@abc.com": (550, b"Mailbox full")})
        with mock.patch.object(services, "send_mail", side_effect=refused), self.assertLogs(LOGGER, "ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                delivery = self.notify_admin()
        self.assertDelivery(delivery, EmailDeliveryStatus.FAILED, 1)

        # Platform staff use the Django admin action.
        self.client.force_login(User.objects.create_superuser(email="root@deskflow.com", password="x"))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/admin/notifications/emaildelivery/",
                {"action": "retry", "_selected_action": [delivery.pk]},
                follow=True,
            )

        self.assertContains(response, "1 failed email(s) queued again.")
        self.assertDelivery(delivery, EmailDeliveryStatus.SENT, 1)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
