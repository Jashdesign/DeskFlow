import re

from django.core import mail
from rest_framework.test import APIClient

from apps.organizations.models import MembershipRole
from apps.tickets import services as ticket_services
from apps.tickets.models import TicketEvent, TicketHistory, TicketStatus
from apps.tickets.tests.helpers import public_url

from .. import services
from ..models import EmailDelivery, EmailDeliveryStatus, Notification, NotificationEvent, NotificationPreference
from .helpers import NotificationTestCase

NEW_PASSWORD = "An0ther-Str0ng-Pass!"


class TicketCreationNotificationTests(NotificationTestCase):
    def test_new_ticket_notifies_the_active_admins_in_app_and_by_email(self):
        self.add_member(self.abc, "former@abc.com", MembershipRole.ADMIN, is_active=False)

        ticket = self.open_ticket()

        notifications = list(Notification.objects.order_by("recipient__user__email"))
        self.assertEqual(
            [(n.recipient, n.event_type, n.ticket, n.in_app) for n in notifications],
            [
                (self.abc_admin, NotificationEvent.TICKET_CREATED, ticket, True),
                (self.abc_admin2, NotificationEvent.TICKET_CREATED, ticket, True),
            ],
        )
        self.assertEqual(notifications[0].title, "New ticket #1")
        self.assertEqual(notifications[0].message, "Carol Customer opened ticket #1: Cannot log in")
        self.assertEqual(set(EmailDelivery.objects.values_list("status", flat=True)), {EmailDeliveryStatus.SENT})

        self.assertEqual(sorted(email.to[0] for email in mail.outbox), ["admin@abc.com", "second.admin@abc.com"])
        email = next(email for email in mail.outbox if email.to == ["admin@abc.com"])
        self.assertEqual(email.subject, "ABC Technologies: New ticket #1")
        self.assertIn("Hello Alice,", email.body)
        self.assertIn("Carol Customer opened ticket #1: Cannot log in", email.body)
        self.assertIn(f"https://app.deskflow.test/organizations/{self.abc.slug}/tickets/1/", email.body)

    def test_confirmed_visitor_request_notifies_the_admins(self):
        with self.captureOnCommitCallbacks(execute=True):
            ticket_services.submit_ticket_request(
                organization=self.abc, email="nina@example.com", first_name="Nina", last_name="Newman",
                subject="Invoice missing", description="I can't find my invoice.",
            )
        token = re.search(r"/confirm-request/([^/\s]+)/", mail.outbox[-1].body).group(1)

        with self.captureOnCommitCallbacks(execute=True):
            response = APIClient().post(
                public_url(self.abc, "ticket-submissions/confirm/"),
                {"token": token, "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.events(self.abc_admin), [NotificationEvent.TICKET_CREATED])
        self.assertEqual(
            Notification.objects.get(recipient=self.abc_admin).message, "Nina Newman opened ticket #1: Invoice missing"
        )
        # The new customer isn't told about the ticket they just opened.
        self.assertFalse(Notification.objects.filter(recipient__user__email="nina@example.com").exists())


class AssignmentNotificationTests(NotificationTestCase):
    def test_the_new_assignee_is_notified_of_assignment_and_reassignment(self):
        ticket = self.create_ticket()

        self.update(self.abc_admin, ticket, assigned_to=self.abc_agent.pk)
        self.update(self.abc_admin, ticket, assigned_to=self.abc_admin2.pk)

        self.assertEqual(self.events(self.abc_agent), [NotificationEvent.TICKET_ASSIGNED])
        self.assertEqual(self.events(self.abc_admin2), [NotificationEvent.TICKET_REASSIGNED])
        reassigned = Notification.objects.get(recipient=self.abc_admin2)
        self.assertEqual(reassigned.title, "Ticket #1 reassigned to you")
        self.assertEqual(reassigned.message, "Ticket #1 (Cannot log in) was reassigned to you.")
        self.assertEqual(sorted(email.to[0] for email in mail.outbox), ["agent@abc.com", "second.admin@abc.com"])

    def test_unchanged_removed_or_self_assignments_notify_nobody(self):
        ticket = self.create_ticket(assigned_to=self.abc_agent)

        self.update(self.abc_admin, ticket, assigned_to=self.abc_agent.pk, priority="HIGH")
        self.update(self.abc_admin, ticket, assigned_to=None)
        self.update(self.abc_admin, ticket, assigned_to=self.abc_admin.pk)

        self.assertFalse(Notification.objects.exists())
        self.assertEqual(mail.outbox, [])


class ReplyNotificationTests(NotificationTestCase):
    def test_customer_reply_goes_to_the_assignee_or_else_the_admins(self):
        ticket = self.create_ticket()
        self.reply(self.abc_customer, ticket)
        self.assertEqual(self.events(self.abc_admin), [NotificationEvent.CUSTOMER_REPLIED])
        self.assertEqual(self.events(self.abc_admin2), [NotificationEvent.CUSTOMER_REPLIED])
        self.assertEqual(self.events(self.abc_agent), [])

        ticket.assigned_to = self.abc_agent
        ticket.save()
        self.reply(self.abc_customer, ticket)
        self.assertEqual(self.events(self.abc_agent), [NotificationEvent.CUSTOMER_REPLIED])
        self.assertEqual(len(self.events(self.abc_admin)), 1)

        # A deactivated assignee is replaced by the admins.
        self.abc_agent.is_active = False
        self.abc_agent.save()
        self.reply(self.abc_customer, ticket)
        self.assertEqual(len(self.events(self.abc_admin)), 2)
        self.assertEqual(self.events(self.abc_customer), [])
        self.assertEqual(
            Notification.objects.filter(recipient=self.abc_admin).last().message,
            "Carol Customer replied to ticket #1: Cannot log in",
        )

    def test_staff_reply_notifies_the_customer_without_its_text(self):
        ticket = self.create_ticket(assigned_to=self.abc_agent)

        self.reply(self.abc_agent, ticket, body="Please clear your browser cookies.")

        (notification,) = Notification.objects.all()
        self.assertEqual(
            (notification.recipient, notification.event_type, notification.title),
            (self.abc_customer, NotificationEvent.SUPPORT_REPLIED, "New reply on your ticket #1"),
        )
        self.assertEqual(notification.message, "The support team replied to your ticket #1 (Cannot log in).")
        (email,) = mail.outbox
        self.assertEqual(email.to, ["customer@abc.com"])
        # Customers get the portal link, and no staff details.
        self.assertIn(f"https://{self.abc.slug}.deskflow.test/tickets/1/", email.body)
        for private in ("cookies", "agent@abc.com", "Bob"):
            self.assertNotIn(private, email.subject + email.body + notification.title + notification.message)

    def test_internal_notes_notify_nobody(self):
        ticket = self.create_ticket(assigned_to=self.abc_agent)

        self.reply(self.abc_admin, ticket, body="Customer is on the legacy plan.", is_internal=True)

        self.assertFalse(Notification.objects.exists())
        self.assertFalse(EmailDelivery.objects.exists())
        self.assertEqual(mail.outbox, [])


class StatusNotificationTests(NotificationTestCase):
    def test_staff_status_changes_notify_the_customer(self):
        ticket = self.create_ticket()
        for status, event, title in (
            ("IN_PROGRESS", NotificationEvent.TICKET_STATUS_CHANGED, "Ticket #1 is now in progress"),
            ("WAITING_ON_CUSTOMER", NotificationEvent.TICKET_STATUS_CHANGED, "Ticket #1 is now waiting on customer"),
            ("RESOLVED", NotificationEvent.TICKET_RESOLVED, "Ticket #1 resolved"),
            ("CLOSED", NotificationEvent.TICKET_CLOSED, "Ticket #1 closed"),
            ("OPEN", NotificationEvent.TICKET_REOPENED, "Ticket #1 reopened"),
        ):
            with self.subTest(status=status):
                self.update(self.abc_agent, ticket, status=status)
                latest = Notification.objects.latest("pk")
                self.assertEqual((latest.recipient, latest.event_type, latest.title), (self.abc_customer, event, title))

        # Setting the current status again is not a change.
        self.update(self.abc_agent, ticket, status="OPEN")
        self.assertEqual(Notification.objects.count(), 5)
        self.assertEqual(len(mail.outbox), 5)

    def test_customer_reopening_and_closing_notify_the_staff(self):
        ticket = self.create_ticket(assigned_to=self.abc_agent, status=TicketStatus.RESOLVED)

        self.customer_action(ticket, "reopen")
        self.customer_action(ticket, "close")

        self.assertEqual(
            self.events(self.abc_agent), [NotificationEvent.TICKET_REOPENED, NotificationEvent.TICKET_CLOSED]
        )
        self.assertEqual(
            Notification.objects.get(event_type=NotificationEvent.TICKET_CLOSED).title,
            "Ticket #1 closed by the customer",
        )
        # Nobody is told about their own action.
        self.assertEqual(self.events(self.abc_customer), [])

    def test_a_reply_that_reopens_a_resolved_ticket_notifies_like_a_reopening(self):
        resolved = self.create_ticket(assigned_to=self.abc_agent, status=TicketStatus.RESOLVED)
        waiting = self.create_ticket(assigned_to=self.abc_agent, status=TicketStatus.WAITING_ON_CUSTOMER)

        self.reply(self.abc_customer, resolved)
        self.reply(self.abc_customer, waiting)

        def events(ticket):
            return list(Notification.objects.filter(ticket=ticket).order_by("pk").values_list("event_type", flat=True))

        self.assertEqual(events(resolved), [NotificationEvent.TICKET_REOPENED, NotificationEvent.CUSTOMER_REPLIED])
        self.assertEqual(events(waiting), [NotificationEvent.CUSTOMER_REPLIED])
        self.assertTrue(
            TicketHistory.objects.filter(
                ticket=resolved, event=TicketEvent.STATUS_CHANGED, old_value="RESOLVED", new_value="OPEN",
                actor=self.abc_customer,
            ).exists()
        )


class NotificationRuleTests(NotificationTestCase):
    def test_each_recipient_chooses_the_channels(self):
        NotificationPreference.objects.create(membership=self.abc_admin, email_enabled=False)
        NotificationPreference.objects.create(membership=self.abc_admin2, in_app_enabled=False)

        self.open_ticket()

        in_app_only = Notification.objects.get(recipient=self.abc_admin)
        self.assertTrue(in_app_only.in_app)
        self.assertFalse(EmailDelivery.objects.filter(notification=in_app_only).exists())
        email_only = Notification.objects.get(recipient=self.abc_admin2)
        self.assertFalse(email_only.in_app)
        self.assertEqual([email.to for email in mail.outbox], [["second.admin@abc.com"]])

    def test_both_channels_off_means_no_notification(self):
        NotificationPreference.objects.create(membership=self.abc_admin, in_app_enabled=False, email_enabled=False)

        self.open_ticket()

        self.assertEqual(self.events(self.abc_admin), [])
        self.assertEqual(self.events(self.abc_admin2), [NotificationEvent.TICKET_CREATED])

    def test_repeating_an_event_never_notifies_anyone_twice(self):
        ticket = self.create_ticket()

        def notify(key):
            services.notify(
                [self.abc_admin, self.abc_admin, self.abc_agent], ticket=ticket,
                event=NotificationEvent.CUSTOMER_REPLIED, key=key, title="New reply", message="A reply.",
            )

        with self.captureOnCommitCallbacks(execute=True):
            notify("comment-1")
            notify("comment-1")
        self.assertEqual(Notification.objects.count(), 2)
        self.assertEqual(EmailDelivery.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

        notify("comment-2")
        self.assertEqual(Notification.objects.count(), 4)

    def test_outsiders_inactive_accounts_and_the_actor_are_skipped(self):
        ticket = self.create_ticket()
        self.abc_agent.user.is_active = False
        self.abc_agent.user.save()

        services.notify(
            [self.xyz_admin, self.abc_agent, self.abc_admin], ticket=ticket, actor=self.abc_admin,
            event=NotificationEvent.CUSTOMER_REPLIED, key="comment-1", title="New reply", message="A reply.",
        )

        self.assertFalse(Notification.objects.exists())
