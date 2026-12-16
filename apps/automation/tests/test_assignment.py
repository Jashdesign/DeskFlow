import re

from django.core import mail
from rest_framework.test import APIClient

from apps.notifications.models import NotificationEvent
from apps.organizations.models import MembershipRole
from apps.tickets import services as ticket_services
from apps.tickets.models import Category, TicketEvent, TicketHistory
from apps.tickets.tests.helpers import public_url

from ..models import CategoryAssignmentRule
from .helpers import AutomationTestCase

NEW_PASSWORD = "An0ther-Str0ng-Pass!"


class CategoryAssignmentTests(AutomationTestCase):
    def setUp(self):
        super().setUp()
        self.rule = CategoryAssignmentRule.objects.create(
            organization=self.abc, category=self.billing, assignee=self.abc_agent
        )

    def add_rule(self, category_name, assignee, **fields):
        category = Category.objects.create(organization=self.abc, name=category_name)
        CategoryAssignmentRule.objects.create(organization=self.abc, category=category, assignee=assignee, **fields)
        return category

    def test_a_new_ticket_in_a_ruled_category_goes_to_the_rules_employee(self):
        ticket = self.open_ticket(category=self.billing.pk)

        self.assertEqual(ticket.assigned_to, self.abc_agent)
        entry = TicketHistory.objects.get(ticket=ticket, event=TicketEvent.ASSIGNEE_CHANGED)
        self.assertIsNone(entry.actor)
        # The assignee hears about it; the admins don't need a "new ticket" alert.
        self.assertEqual(self.events(self.abc_agent), [NotificationEvent.TICKET_ASSIGNED])
        self.assertEqual(self.events(self.abc_admin), [])
        self.assertEqual([email.to for email in mail.outbox], [["agent@abc.com"]])
        self.assertEqual(mail.outbox[0].subject, "ABC Technologies: Ticket #1 assigned to you")

    def test_tickets_without_a_ruled_category_stay_unassigned(self):
        other = Category.objects.create(organization=self.abc, name="Hardware")

        for data in ({}, {"category": other.pk}):
            with self.subTest(data=data):
                ticket = self.open_ticket(**data)
                self.assertIsNone(ticket.assigned_to)
                self.assertEqual(self.events(self.abc_admin)[-1], NotificationEvent.TICKET_CREATED)

    def test_a_confirmed_visitor_request_is_assigned_too(self):
        with self.captureOnCommitCallbacks(execute=True):
            ticket_services.submit_ticket_request(
                organization=self.abc, email="nina@example.com", first_name="Nina", last_name="Newman",
                subject="Invoice missing", description="I can't find my invoice.", category=self.billing,
            )
        token = re.search(r"/confirm-request/([^/\s]+)/", mail.outbox[-1].body).group(1)

        with self.captureOnCommitCallbacks(execute=True):
            response = APIClient().post(
                public_url(self.abc, "ticket-submissions/confirm/"),
                {"token": token, "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.abc.tickets.get().assigned_to, self.abc_agent)
        self.assertEqual(self.events(self.abc_agent), [NotificationEvent.TICKET_ASSIGNED])

    def test_turning_assignment_off_leaves_tickets_unassigned(self):
        for switch in ("category_auto_assignment_enabled", "is_enabled"):
            with self.subTest(switch=switch):
                self.configure(**{switch: False})
                self.assertIsNone(self.open_ticket(category=self.billing.pk).assigned_to)
                self.configure(**{switch: True})

    def test_rules_whose_assignee_cannot_take_tickets_are_ignored(self):
        former_agent = self.add_member(self.abc, "former@abc.com", MembershipRole.AGENT, is_active=False)
        locked_agent = self.add_member(self.abc, "locked@abc.com", MembershipRole.AGENT)
        locked_agent.user.is_active = False
        locked_agent.user.save()
        # Rules can only be made for active employees, but people change after that.
        categories = [
            self.add_rule("Paused", self.abc_agent, is_active=False),
            self.add_rule("Former", former_agent),
            self.add_rule("Locked", locked_agent),
            self.add_rule("Now a customer", self.abc_customer),
            self.add_rule("Elsewhere", self.xyz_admin),
        ]
        for category in categories:
            with self.subTest(category=category.name):
                ticket = self.open_ticket(category=category.pk)
                self.assertIsNone(ticket.assigned_to)
                self.assertEqual(self.events(self.abc_admin)[-1], NotificationEvent.TICKET_CREATED)

    def test_deactivating_the_assignee_keeps_earlier_assignments(self):
        assigned = self.open_ticket(category=self.billing.pk)

        self.abc_agent.is_active = False
        self.abc_agent.save()
        later = self.open_ticket(category=self.billing.pk)

        assigned.refresh_from_db()
        self.assertEqual(assigned.assigned_to, self.abc_agent)
        self.assertIsNone(later.assigned_to)

    def test_only_new_tickets_are_assigned_by_category(self):
        ticket = self.open_ticket()

        self.update(self.abc_admin, ticket, category=self.billing.pk)

        ticket.refresh_from_db()
        self.assertIsNone(ticket.assigned_to)
