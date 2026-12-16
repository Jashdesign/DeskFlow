"""Shared setup for the automation tests."""

from datetime import timedelta

from django.utils import timezone

from apps.notifications.tests.helpers import NotificationTestCase
from apps.tickets.models import Category
from apps.tickets.tests.helpers import organization_url

from .. import processing
from ..models import OrganizationAutomationSettings, TicketSLA


class AutomationTestCase(NotificationTestCase):
    """NotificationTestCase plus an ABC "Billing" category and scheduler helpers."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.billing = Category.objects.create(organization=cls.abc, name="Billing")

    def configure(self, organization=None, **fields):
        OrganizationAutomationSettings.objects.update_or_create(organization=organization or self.abc, defaults=fields)

    def sla(self, ticket):
        return TicketSLA.objects.get(ticket=ticket)

    def make_due(self, ticket, *fields):
        """Move the ticket's deadlines into the past, as if time had passed."""
        past = timezone.now() - timedelta(seconds=1)
        TicketSLA.objects.filter(ticket=ticket).update(**{field: past for field in fields})

    def run_automation(self):
        """One scheduler run, including the emails it queues."""
        with self.captureOnCommitCallbacks(execute=True):
            return processing.run_due_automation()

    def automation_url(self, suffix, organization=None):
        return organization_url(organization or self.abc, f"automation/{suffix}")
