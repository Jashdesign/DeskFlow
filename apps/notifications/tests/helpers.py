"""Shared setup for the notification and automation tests."""

from django.test import override_settings

from apps.organizations.models import MembershipRole
from apps.tickets.models import Ticket
from apps.tickets.tests.helpers import TicketTestCase, organization_url, public_url

from ..models import Notification

TICKET = {"subject": "Cannot log in", "description": "The login page keeps reloading."}


@override_settings(ORGANIZATION_PORTAL_URL="https://{slug}.deskflow.test")
class NotificationTestCase(TicketTestCase):
    """
    TicketTestCase's organisations plus a second ABC admin.

    The request helpers run the request's on-commit callbacks, so emails are
    really sent: the test runner runs Celery tasks in-process, and Django's
    test email backend collects them in mail.outbox.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.abc_admin2 = cls.add_member(cls.abc, "second.admin@abc.com", MembershipRole.ADMIN, "Sam", "Second")

    def request(self, method, membership, url, data=None):
        self.authenticate(membership.user)
        with self.captureOnCommitCallbacks(execute=True):
            return getattr(self.client, method)(url, data or {}, format="json")

    def open_ticket(self, customer=None, **data):
        customer = customer or self.abc_customer
        response = self.request("post", customer, public_url(customer.organization, "tickets/"), {**TICKET, **data})
        self.assertEqual(response.status_code, 201, response.content)
        return Ticket.objects.get(organization=customer.organization, number=response.json()["number"])

    def update(self, membership, ticket, **changes):
        url = organization_url(ticket.organization, f"tickets/{ticket.number}/")
        response = self.request("patch", membership, url, changes)
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def reply(self, membership, ticket, body="Any news?", **fields):
        if membership.role == MembershipRole.CUSTOMER:
            url = public_url(ticket.organization, f"tickets/{ticket.number}/comments/")
        else:
            url = organization_url(ticket.organization, f"tickets/{ticket.number}/comments/")
        response = self.request("post", membership, url, {"body": body, **fields})
        self.assertEqual(response.status_code, 201, response.content)
        return response

    def customer_action(self, ticket, action, customer=None):
        url = public_url(ticket.organization, f"tickets/{ticket.number}/{action}/")
        response = self.request("post", customer or self.abc_customer, url)
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def events(self, membership):
        """The event types of ``membership``'s notifications, oldest first."""
        return list(
            Notification.objects.filter(recipient=membership).order_by("pk").values_list("event_type", flat=True)
        )
