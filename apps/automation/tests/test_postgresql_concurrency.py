"""
The scheduler and assignment rules under real concurrent transactions.

Each competing worker or request runs in its own thread with its own
database connection. SQLite has no row locks, so these tests are skipped
there.
"""

import threading
from datetime import timedelta
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE
from apps.notifications.models import Notification, NotificationEvent
from apps.organizations.models import Membership, MembershipRole, Organization
from apps.organizations.tests.helpers import PASSWORD
from apps.organizations.tests.test_postgresql_concurrency import run_concurrently
from apps.tickets import services as ticket_services
from apps.tickets.models import Category, Ticket, TicketEvent, TicketHistory, TicketStatus
from apps.tickets.tests.test_postgresql_concurrency import SAFETY_TIMEOUT_SECONDS, after_all_arrive

from .. import processing
from ..models import CategoryAssignmentRule, OrganizationAutomationSettings, TicketSLA
from ..serializers import RULE_EXISTS, AssignmentRuleWriteSerializer

User = get_user_model()


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], CACHES=LOCAL_MEMORY_CACHE)
class SchedulerConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        self.admin = self.add_member("admin@abc.com", MembershipRole.ADMIN)
        self.agent = self.add_member("agent@abc.com", MembershipRole.AGENT)
        customer = self.add_member("customer@abc.com", MembershipRole.CUSTOMER)
        self.ticket = ticket_services.create_customer_ticket(
            organization=self.organization, user=customer.user, subject="Cannot log in", description="Help."
        )

    def add_member(self, email, role):
        user = User.objects.create_user(email=email, password=PASSWORD)
        return Membership.objects.create(user=user, organization=self.organization, role=role)

    def make_due(self, field):
        TicketSLA.objects.filter(ticket=self.ticket).update(**{field: timezone.now() - timedelta(seconds=1)})

    def run_two_schedulers(self):
        """Two scheduler runs that both pick their due tickets before either handles one."""
        both_selected = after_all_arrive(processing._due_ticket_ids, 2)
        with mock.patch.object(processing, "_due_ticket_ids", both_selected):
            outcomes = run_concurrently(processing.run_due_automation, processing.run_due_automation)
        results = [result for result, _ in outcomes]
        for result in results:
            self.assertIsInstance(result, dict, outcomes)
        return results

    def test_two_schedulers_record_a_breach_once(self):
        self.make_due("first_response_due_at")
        mail.outbox.clear()

        results = self.run_two_schedulers()

        self.assertEqual(sorted(result["first_response_breaches"] for result in results), [[0, 0], [1, 0]])
        self.assertIsNotNone(TicketSLA.objects.get(ticket=self.ticket).first_response_breached_at)
        breach = Notification.objects.get(event_type=NotificationEvent.FIRST_RESPONSE_SLA_BREACHED)
        self.assertEqual(breach.recipient, self.admin)
        self.assertEqual([email.to for email in mail.outbox], [["admin@abc.com"]])

    def test_two_workers_close_a_resolved_ticket_once(self):
        OrganizationAutomationSettings.objects.filter(organization=self.organization).update(auto_close_enabled=True)
        ticket_services.update_ticket(self.ticket, self.agent, {"status": TicketStatus.RESOLVED})
        self.make_due("auto_close_due_at")

        results = self.run_two_schedulers()

        self.assertEqual(sorted(result["auto_closes"] for result in results), [[0, 0], [1, 0]])
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, TicketStatus.CLOSED)
        closings = TicketHistory.objects.filter(ticket=self.ticket, event=TicketEvent.STATUS_CHANGED, actor=None)
        self.assertEqual(list(closings.values_list("new_value", flat=True)), [TicketStatus.CLOSED])
        self.assertEqual(Notification.objects.filter(event_type=NotificationEvent.TICKET_AUTO_CLOSED).count(), 1)

    def test_the_scheduler_skips_a_ticket_a_request_is_changing(self):
        self.make_due("first_response_due_at")
        locked = threading.Event()
        scheduler_finished = threading.Event()

        def hold_ticket_lock():
            try:
                with transaction.atomic():
                    Ticket.objects.select_for_update().get(pk=self.ticket.pk)
                    locked.set()
                    scheduler_finished.wait(SAFETY_TIMEOUT_SECONDS)
            finally:
                connection.close()  # this thread's own connection

        request = threading.Thread(target=hold_ticket_lock)
        request.start()
        try:
            self.assertTrue(locked.wait(SAFETY_TIMEOUT_SECONDS), "The request never took its lock.")
            result = processing.run_due_automation()
            # Had the scheduler waited for the lock, the request would have
            # given up after the safety timeout first.
            still_locked = request.is_alive()
        finally:
            scheduler_finished.set()
            request.join(SAFETY_TIMEOUT_SECONDS)

        self.assertEqual(result["first_response_breaches"], [0, 0])
        self.assertTrue(still_locked)
        self.assertIsNone(TicketSLA.objects.get(ticket=self.ticket).first_response_breached_at)
        # The next run picks it up.
        self.assertEqual(processing.run_due_automation()["first_response_breaches"], [1, 0])

    def test_simultaneous_rules_for_one_category_create_one(self):
        category = Category.objects.create(organization=self.organization, name="Billing")
        token = AccessToken.for_user(self.admin.user)
        both_validated = after_all_arrive(AssignmentRuleWriteSerializer.validate, 2)

        def create_rule(assignee):
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            return client.post(
                f"/api/v1/organizations/{self.organization.slug}/automation/assignment-rules/",
                {"category": category.pk, "assignee": assignee.pk},
                format="json",
            )

        with mock.patch.object(AssignmentRuleWriteSerializer, "validate", both_validated):
            outcomes = run_concurrently(lambda: create_rule(self.agent), lambda: create_rule(self.admin))

        responses = sorted((result for result, _ in outcomes), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [201, 400])
        self.assertEqual(responses[1].json(), {"category": [RULE_EXISTS]})
        self.assertEqual(CategoryAssignmentRule.objects.filter(is_active=True).count(), 1)
