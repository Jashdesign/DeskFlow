from datetime import timedelta
from unittest import mock

from django.core import mail
from django.utils import timezone

from apps.notifications.models import Notification, NotificationEvent, NotificationPreference
from apps.organizations.models import MembershipRole
from apps.tickets.models import TicketStatus

from .. import processing
from ..models import TicketSLA
from .helpers import AutomationTestCase

FIRST_RESPONSE = NotificationEvent.FIRST_RESPONSE_SLA_BREACHED
RESOLUTION = NotificationEvent.RESOLUTION_SLA_BREACHED
NOTHING_DUE = {
    "first_response_breaches": [0, 0],
    "resolution_breaches": [0, 0],
    "customer_reminders": [0, 0],
    "auto_closes": [0, 0],
}


def breach_events():
    return list(
        Notification.objects.filter(event_type__in=[FIRST_RESPONSE, RESOLUTION])
        .order_by("recipient__user__email", "pk")
        .values_list("recipient__user__email", "event_type")
    )


class SLATrackingTests(AutomationTestCase):
    def test_deadlines_are_fixed_from_the_settings_when_a_ticket_is_created(self):
        self.configure(first_response_sla_minutes=60, resolution_sla_minutes=240)

        ticket = self.open_ticket()

        sla = self.sla(ticket)
        self.assertEqual(sla.first_response_due_at, ticket.created_at + timedelta(minutes=60))
        self.assertEqual(sla.resolution_due_at, ticket.created_at + timedelta(minutes=240))
        # Changing the targets later only affects new tickets.
        self.configure(first_response_sla_minutes=15, resolution_sla_minutes=30)
        self.assertEqual(self.sla(ticket).first_response_due_at, sla.first_response_due_at)

    def test_no_deadlines_while_slas_or_automation_are_off(self):
        for switch in ("sla_enabled", "is_enabled"):
            with self.subTest(switch=switch):
                self.configure(**{switch: False})
                sla = self.sla(self.open_ticket())
                self.assertEqual((sla.first_response_due_at, sla.resolution_due_at), (None, None))
                self.configure(**{switch: True})

    def test_only_a_public_staff_reply_stops_the_first_response_clock(self):
        ticket = self.open_ticket()

        self.reply(self.abc_customer, ticket, "Anyone there?")
        self.reply(self.abc_agent, ticket, "Checking the logs.", is_internal=True)
        self.assertIsNone(self.sla(ticket).first_responded_at)

        self.reply(self.abc_agent, ticket, "Please clear your cookies.")
        first_responded_at = self.sla(ticket).first_responded_at
        self.assertIsNotNone(first_responded_at)
        self.reply(self.abc_admin, ticket, "Following up.")
        self.assertEqual(self.sla(ticket).first_responded_at, first_responded_at)

    def test_resolving_stops_the_resolution_clock_but_reopening_does_not_restart_it(self):
        ticket = self.open_ticket()
        due_at = self.sla(ticket).resolution_due_at

        self.update(self.abc_agent, ticket, status=TicketStatus.RESOLVED)
        resolved_at = self.sla(ticket).resolved_at
        self.assertIsNotNone(resolved_at)
        self.update(self.abc_agent, ticket, status=TicketStatus.CLOSED)
        self.assertEqual(self.sla(ticket).resolved_at, resolved_at)

        self.update(self.abc_agent, ticket, status=TicketStatus.OPEN)
        sla = self.sla(ticket)
        self.assertIsNone(sla.resolved_at)
        self.assertEqual(sla.resolution_due_at, due_at)

    def test_tickets_from_before_automation_get_tracking_without_deadlines(self):
        ticket = self.create_ticket()
        self.assertFalse(TicketSLA.objects.filter(ticket=ticket).exists())

        self.update(self.abc_agent, ticket, status=TicketStatus.RESOLVED)

        sla = self.sla(ticket)
        self.assertIsNotNone(sla.resolved_at)
        self.assertEqual((sla.first_response_due_at, sla.resolution_due_at), (None, None))


class SLABreachTests(AutomationTestCase):
    def test_a_missed_first_response_is_recorded_once_and_escalated(self):
        ticket = self.open_ticket()
        self.update(self.abc_admin, ticket, assigned_to=self.abc_agent.pk)
        self.assertEqual(self.run_automation(), NOTHING_DUE)
        mail.outbox.clear()

        self.make_due(ticket, "first_response_due_at")
        self.assertEqual(self.run_automation(), {**NOTHING_DUE, "first_response_breaches": [1, 0]})

        self.assertIsNotNone(self.sla(ticket).first_response_breached_at)
        self.assertEqual(
            breach_events(),
            [
                ("admin@abc.com", FIRST_RESPONSE),
                ("agent@abc.com", FIRST_RESPONSE),
                ("second.admin@abc.com", FIRST_RESPONSE),
            ],
        )
        notification = Notification.objects.get(recipient=self.abc_agent, event_type=FIRST_RESPONSE)
        self.assertEqual(notification.title, "Ticket #1 missed its first-response SLA")
        self.assertEqual(notification.message, "Ticket #1 (Cannot log in) passed its first-response deadline.")
        self.assertEqual(len(mail.outbox), 3)
        # The customer isn't told about internal targets.
        self.assertEqual(self.events(self.abc_customer), [])

        self.assertEqual(self.run_automation(), NOTHING_DUE)
        self.assertEqual(len(breach_events()), 3)

    def test_a_stale_list_of_due_tickets_never_repeats_an_action(self):
        ticket = self.open_ticket()
        self.make_due(ticket, "first_response_due_at")
        due = processing.first_response_breaches_due
        # Another worker picked the ticket and then handled it first.
        stale_ids = processing._due_ticket_ids(due, timezone.now())
        self.run_automation()

        with mock.patch.object(processing, "_due_ticket_ids", return_value=stale_ids):
            result = processing._process(due, processing._record_first_response_breach, timezone.now())

        self.assertEqual(stale_ids, [ticket.pk])
        self.assertEqual(result, [0, 0])
        self.assertEqual(len(breach_events()), 2)

    def test_a_missed_resolution_goes_to_the_admins_of_an_unassigned_ticket(self):
        ticket = self.open_ticket()
        self.reply(self.abc_agent, ticket, "Looking into it.")

        self.make_due(ticket, "first_response_due_at", "resolution_due_at")
        result = self.run_automation()

        self.assertEqual(result, {**NOTHING_DUE, "resolution_breaches": [1, 0]})
        self.assertEqual(breach_events(), [("admin@abc.com", RESOLUTION), ("second.admin@abc.com", RESOLUTION)])
        self.assertEqual(
            Notification.objects.filter(event_type=RESOLUTION).first().message,
            "Ticket #1 (Cannot log in) passed its resolution deadline.",
        )

    def test_a_reopened_ticket_can_still_miss_its_original_deadline(self):
        ticket = self.open_ticket()
        self.reply(self.abc_agent, ticket, "Fixed, please try again.")
        self.update(self.abc_agent, ticket, status=TicketStatus.RESOLVED)
        self.customer_action(ticket, "reopen")

        self.make_due(ticket, "resolution_due_at")

        self.assertEqual(self.run_automation()["resolution_breaches"], [1, 0])

    def test_finished_tickets_miss_no_deadlines(self):
        resolved, closed = self.open_ticket(), self.open_ticket()
        self.update(self.abc_agent, resolved, status=TicketStatus.RESOLVED)
        self.customer_action(closed, "close")

        for ticket in (resolved, closed):
            self.make_due(ticket, "first_response_due_at", "resolution_due_at")

        self.assertEqual(self.run_automation(), NOTHING_DUE)
        self.assertEqual(breach_events(), [])

    def test_breaches_are_recorded_without_alerts_when_escalation_is_off(self):
        self.configure(sla_escalation_enabled=False)
        ticket = self.open_ticket()

        self.make_due(ticket, "first_response_due_at", "resolution_due_at")
        result = self.run_automation()

        self.assertEqual(result, {**NOTHING_DUE, "first_response_breaches": [1, 0], "resolution_breaches": [1, 0]})
        sla = self.sla(ticket)
        self.assertIsNotNone(sla.first_response_breached_at)
        self.assertIsNotNone(sla.resolution_breached_at)
        self.assertEqual(breach_events(), [])

    def test_turning_slas_off_cancels_pending_breaches(self):
        ticket = self.open_ticket()
        self.make_due(ticket, "first_response_due_at", "resolution_due_at")

        for changes in ({"sla_enabled": False}, {"is_enabled": False}):
            with self.subTest(changes=changes):
                self.configure(**changes)
                self.assertEqual(self.run_automation(), NOTHING_DUE)
                self.configure(sla_enabled=True, is_enabled=True)

        self.abc.is_active = False
        self.abc.save()
        self.assertEqual(self.run_automation(), NOTHING_DUE)
        self.assertIsNone(self.sla(ticket).first_response_breached_at)

    def test_breach_alerts_follow_each_recipients_preferences(self):
        NotificationPreference.objects.create(membership=self.abc_admin, in_app_enabled=False, email_enabled=False)
        NotificationPreference.objects.create(membership=self.abc_admin2, email_enabled=False)
        ticket = self.open_ticket()
        mail.outbox.clear()

        self.make_due(ticket, "first_response_due_at")
        self.run_automation()

        self.assertEqual(breach_events(), [("second.admin@abc.com", FIRST_RESPONSE)])
        self.assertEqual(mail.outbox, [])

    def test_other_organisations_tickets_are_handled_by_their_own_settings(self):
        xyz_customer = self.add_member(self.xyz, "customer@xyz.com", MembershipRole.CUSTOMER, "Yara", "Customer")
        abc_ticket, xyz_ticket = self.open_ticket(), self.open_ticket(customer=xyz_customer)
        self.configure(organization=self.xyz, sla_escalation_enabled=False)

        for ticket in (abc_ticket, xyz_ticket):
            self.make_due(ticket, "first_response_due_at")
        self.assertEqual(self.run_automation()["first_response_breaches"], [2, 0])

        breach_alerts = Notification.objects.filter(event_type=FIRST_RESPONSE)
        self.assertEqual(set(breach_alerts.values_list("recipient__organization", flat=True)), {self.abc.pk})
