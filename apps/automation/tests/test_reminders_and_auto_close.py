from datetime import timedelta

from django.core import mail
from django.utils import timezone

from apps.notifications.models import Notification, NotificationEvent
from apps.tickets.models import TicketComment, TicketEvent, TicketHistory, TicketStatus

from .helpers import AutomationTestCase

REMINDER = NotificationEvent.CUSTOMER_REMINDER
AUTO_CLOSED = NotificationEvent.TICKET_AUTO_CLOSED


class CustomerReminderTests(AutomationTestCase):
    def wait_for_customer(self, ticket):
        self.update(self.abc_agent, ticket, status=TicketStatus.WAITING_ON_CUSTOMER)

    def test_a_ticket_waiting_on_the_customer_gets_one_reminder(self):
        self.configure(customer_waiting_reminder_minutes=120)
        ticket = self.open_ticket()

        self.wait_for_customer(ticket)
        self.assertAlmostEqual(
            self.sla(ticket).customer_reminder_due_at,
            timezone.now() + timedelta(minutes=120),
            delta=timedelta(seconds=10),
        )
        self.assertEqual(self.run_automation()["customer_reminders"], [0, 0])
        mail.outbox.clear()

        self.make_due(ticket, "customer_reminder_due_at")
        self.assertEqual(self.run_automation()["customer_reminders"], [1, 0])
        self.assertEqual(self.run_automation()["customer_reminders"], [0, 0])

        reminder = Notification.objects.get(event_type=REMINDER)
        self.assertEqual(reminder.recipient, self.abc_customer)
        self.assertEqual(reminder.title, "Ticket #1 is waiting for your reply")
        (email,) = mail.outbox
        self.assertEqual(email.to, ["customer@abc.com"])
        self.assertEqual(email.subject, "ABC Technologies: Ticket #1 is waiting for your reply")
        self.assertIn(f"https://{self.abc.slug}.deskflow.test/tickets/1/", email.body)
        self.assertIsNotNone(self.sla(ticket).customer_reminder_sent_at)

    def test_a_reply_cancels_the_reminder_and_each_new_wait_gets_its_own(self):
        ticket = self.open_ticket()
        self.wait_for_customer(ticket)
        self.make_due(ticket, "customer_reminder_due_at")

        self.reply(self.abc_customer, ticket, "Here is the screenshot.")
        self.assertIsNone(self.sla(ticket).customer_reminder_due_at)
        self.assertEqual(self.run_automation()["customer_reminders"], [0, 0])

        for _ in range(2):
            self.wait_for_customer(ticket)
            self.make_due(ticket, "customer_reminder_due_at")
            self.assertEqual(self.run_automation()["customer_reminders"], [1, 0])
            self.reply(self.abc_customer, ticket, "Still broken.")

        self.assertEqual(self.events(self.abc_customer).count(REMINDER), 2)

    def test_no_reminder_when_reminders_are_off_or_the_ticket_moved_on(self):
        self.configure(customer_reminders_enabled=False)
        ticket = self.open_ticket()
        self.wait_for_customer(ticket)
        self.assertIsNone(self.sla(ticket).customer_reminder_due_at)

        # Turned off after the wait started.
        self.configure(customer_reminders_enabled=True)
        ticket = self.open_ticket()
        self.wait_for_customer(ticket)
        self.make_due(ticket, "customer_reminder_due_at")
        self.configure(customer_reminders_enabled=False)
        self.assertEqual(self.run_automation()["customer_reminders"], [0, 0])

        # Resolved while waiting.
        self.configure(customer_reminders_enabled=True)
        self.update(self.abc_agent, ticket, status=TicketStatus.RESOLVED)
        self.assertIsNone(self.sla(ticket).customer_reminder_due_at)
        self.assertEqual(self.run_automation()["customer_reminders"], [0, 0])
        self.assertNotIn(REMINDER, self.events(self.abc_customer))


class AutoCloseTests(AutomationTestCase):
    def resolve(self, ticket):
        self.update(self.abc_agent, ticket, status=TicketStatus.RESOLVED)

    def status(self, ticket):
        ticket.refresh_from_db()
        return ticket.status

    def test_resolved_tickets_stay_resolved_by_default(self):
        ticket = self.open_ticket()
        self.resolve(ticket)

        self.assertIsNone(self.sla(ticket).auto_close_due_at)
        self.assertEqual(self.run_automation()["auto_closes"], [0, 0])
        self.assertEqual(self.status(ticket), TicketStatus.RESOLVED)

    def test_a_resolved_ticket_closes_after_the_configured_days(self):
        self.configure(auto_close_enabled=True, auto_close_resolved_after_days=3)
        ticket = self.open_ticket()
        self.resolve(ticket)
        sla = self.sla(ticket)
        self.assertAlmostEqual(sla.auto_close_due_at, timezone.now() + timedelta(days=3), delta=timedelta(seconds=10))
        self.assertEqual(self.run_automation()["auto_closes"], [0, 0])
        mail.outbox.clear()

        self.make_due(ticket, "auto_close_due_at")
        self.assertEqual(self.run_automation()["auto_closes"], [1, 0])
        self.assertEqual(self.run_automation()["auto_closes"], [0, 0])

        self.assertEqual(self.status(ticket), TicketStatus.CLOSED)
        entry = TicketHistory.objects.filter(ticket=ticket, event=TicketEvent.STATUS_CHANGED).latest("pk")
        self.assertEqual((entry.actor, entry.old_value, entry.new_value), (None, "RESOLVED", "CLOSED"))
        closed_sla = self.sla(ticket)
        self.assertIsNotNone(closed_sla.auto_closed_at)
        self.assertEqual(closed_sla.resolved_at, sla.resolved_at)

        self.assertEqual(self.events(self.abc_customer), [NotificationEvent.TICKET_RESOLVED, AUTO_CLOSED])
        self.assertEqual(Notification.objects.filter(event_type=AUTO_CLOSED).count(), 1)
        (email,) = mail.outbox
        self.assertEqual(email.subject, "ABC Technologies: Ticket #1 closed automatically")
        self.assertIn("Open a new ticket if you need more help.", email.body)

    def test_reopened_tickets_are_not_closed(self):
        self.configure(auto_close_enabled=True)
        reopened, replied = self.open_ticket(), self.open_ticket()
        for ticket in (reopened, replied):
            self.resolve(ticket)
            self.make_due(ticket, "auto_close_due_at")

        self.customer_action(reopened, "reopen")
        self.reply(self.abc_customer, replied, "It happened again.")

        self.assertEqual(self.run_automation()["auto_closes"], [0, 0])
        self.assertEqual((self.status(reopened), self.status(replied)), (TicketStatus.OPEN, TicketStatus.OPEN))
        self.assertIsNone(self.sla(reopened).auto_close_due_at)

    def test_a_customer_reply_after_resolution_prevents_closing(self):
        self.configure(auto_close_enabled=True)
        ticket = self.open_ticket()
        self.resolve(ticket)
        self.make_due(ticket, "auto_close_due_at")
        # Replies reopen resolved tickets; this one was stored without that.
        TicketComment.objects.create(ticket=ticket, author=self.abc_customer, body="Wait, one more thing.")

        self.run_automation()

        self.assertEqual(self.status(ticket), TicketStatus.RESOLVED)
        self.assertIsNone(self.sla(ticket).auto_close_due_at)
        self.assertNotIn(AUTO_CLOSED, self.events(self.abc_customer))

    def test_only_resolved_tickets_close_and_only_while_closing_is_on(self):
        self.configure(auto_close_enabled=True)
        open_ticket, resolved = self.open_ticket(), self.open_ticket()
        self.resolve(resolved)
        self.make_due(open_ticket, "auto_close_due_at")
        self.make_due(resolved, "auto_close_due_at")
        self.configure(auto_close_enabled=False)

        self.assertEqual(self.run_automation()["auto_closes"], [0, 0])

        self.configure(auto_close_enabled=True)
        self.assertEqual(self.run_automation()["auto_closes"], [1, 0])
        self.assertEqual((self.status(open_ticket), self.status(resolved)), (TicketStatus.OPEN, TicketStatus.CLOSED))
