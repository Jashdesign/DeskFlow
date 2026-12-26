"""
Plan limits, the default plan, subscription assignment and suspension under
real concurrent transactions.

Each competing operation runs in its own thread with its own database
connection. The threads meet before the step that takes the lock, and the
first one keeps its transaction open afterwards, so without the lock both
would pass the check. The assertions look only at the outcome, never at how
long anything took. SQLite ignores SELECT ... FOR UPDATE, so these tests are
skipped there.
"""

import itertools
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.helpers import LOCAL_MEMORY_CACHE
from apps.organizations import services as organization_services
from apps.organizations.models import Invitation, Membership, MembershipRole, Organization
from apps.organizations.tests.helpers import PASSWORD
from apps.organizations.tests.test_postgresql_concurrency import NEW_PASSWORD, hold_transaction_after, run_concurrently
from apps.tickets import services as ticket_services
from apps.tickets.models import Ticket, TicketAttachment
from apps.tickets.tests.helpers import PDF, upload
from apps.tickets.tests.test_postgresql_concurrency import SAFETY_TIMEOUT_SECONDS

from .. import access, services
from ..models import AuditAction, OrganizationSubscription, Plan, PlatformAuditLog, SubscriptionStatus

User = get_user_model()


def first_calls_meet(function, parties):
    """
    The first ``parties`` calls of ``function`` wait for each other before it
    runs; later calls, such as a retry, run at once.
    """
    barrier = threading.Barrier(parties, timeout=SAFETY_TIMEOUT_SECONDS)
    calls = itertools.count()

    def wrapper(*args, **kwargs):
        if next(calls) < parties:
            barrier.wait()
        return function(*args, **kwargs)

    return wrapper


def failures(outcomes):
    return [result for result, _ in outcomes if isinstance(result, Exception)]


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
)
class PlatformConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="ABC Technologies", email="support@abc.com")
        self.admin = self.add_member("admin@abc.com", MembershipRole.ADMIN)
        self.plan = Plan.objects.create(name="Limited", code="limited")
        OrganizationSubscription.objects.create(
            organization=self.organization, plan=self.plan, status=SubscriptionStatus.ACTIVE, starts_at=timezone.now()
        )
        self.platform_admin = User.objects.create_superuser(email="root@deskflow.test", password=PASSWORD)

    def add_member(self, email, role):
        user = User.objects.create_user(email=email, password=PASSWORD)
        return Membership.objects.create(user=user, organization=self.organization, role=role)

    def set_limits(self, **fields):
        Plan.objects.filter(pk=self.plan.pk).update(**fields)

    def invite(self, email):
        return organization_services.invite_employee(
            organization=self.organization, email=email, role=MembershipRole.AGENT, invited_by=self.admin.user
        )

    def test_simultaneous_invitations_stay_within_the_staff_limit(self):
        self.set_limits(max_staff_members=2)  # the admin and one more

        hold = hold_transaction_after(first_calls_meet(access.ensure_can_invite_staff, 2))
        with mock.patch.object(access, "ensure_can_invite_staff", hold):
            outcomes = run_concurrently(lambda: self.invite("one@example.com"), lambda: self.invite("two@example.com"))

        errors = failures(outcomes)
        self.assertEqual(len(errors), 1, outcomes)
        self.assertIsInstance(errors[0], access.PlanRestricted)
        self.assertEqual(len(hold.passed), 1)
        self.assertEqual(Invitation.objects.count(), 1)

    def test_simultaneous_acceptances_stay_within_the_staff_limit(self):
        self.invite("one@example.com")
        self.invite("two@example.com")
        tokens = [re.search(r"/accept-invitation/([^/\s]+)/", email.body).group(1) for email in mail.outbox]
        self.set_limits(max_staff_members=2)  # room for one of the two

        def accept(token):
            data = {
                "token": token,
                "first_name": "Nina",
                "last_name": "Newman",
                "password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            }
            return lambda: APIClient().post("/api/v1/invitations/accept/", data, format="json")

        hold = hold_transaction_after(first_calls_meet(access.ensure_can_add_staff, 2))
        with mock.patch.object(access, "ensure_can_add_staff", hold):
            outcomes = run_concurrently(accept(tokens[0]), accept(tokens[1]))

        self.assertEqual(sorted(response.status_code for response, _ in outcomes), [201, 403])
        self.assertEqual(access.active_staff(self.organization.pk).count(), 2)
        # The refused acceptance created no account.
        self.assertEqual(User.objects.filter(email__in=["one@example.com", "two@example.com"]).count(), 1)

    def test_simultaneous_tickets_stay_within_the_monthly_limit(self):
        self.set_limits(max_monthly_tickets=1)
        customers = [self.add_member(f"customer{number}@abc.com", MembershipRole.CUSTOMER) for number in (1, 2)]

        def open_ticket(customer):
            return lambda: ticket_services.create_customer_ticket(
                organization=self.organization, user=customer.user, subject="Cannot log in", description="Help"
            )

        meet = first_calls_meet(ticket_services.allocate_ticket_number, 2)
        hold = hold_transaction_after(access.ensure_can_create_ticket)
        with (
            mock.patch.object(ticket_services, "allocate_ticket_number", meet),
            mock.patch.object(access, "ensure_can_create_ticket", hold),
        ):
            outcomes = run_concurrently(open_ticket(customers[0]), open_ticket(customers[1]))

        errors = failures(outcomes)
        self.assertEqual(len(errors), 1, outcomes)
        self.assertIsInstance(errors[0], access.PlanRestricted)
        self.assertEqual(Ticket.objects.count(), 1)

    def test_simultaneous_uploads_stay_within_the_storage_limit(self):
        media_root = tempfile.mkdtemp(prefix="deskflow-test-media-")
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=media_root))
        self.set_limits(max_storage_bytes=len(PDF))
        customer = self.add_member("customer@abc.com", MembershipRole.CUSTOMER)
        tickets = [
            ticket_services.create_customer_ticket(
                organization=self.organization, user=customer.user, subject=f"Ticket {number}", description="Help"
            )
            for number in (1, 2)
        ]

        def reply(ticket):
            # Different tickets, so the replies don't wait for each other's ticket lock.
            return lambda: ticket_services.add_comment(ticket, customer, body="Logs", attachments=[upload()])

        hold = hold_transaction_after(first_calls_meet(access.ensure_can_store_attachments, 2))
        with mock.patch.object(access, "ensure_can_store_attachments", hold):
            outcomes = run_concurrently(reply(tickets[0]), reply(tickets[1]))

        errors = failures(outcomes)
        self.assertEqual(len(errors), 1, outcomes)
        self.assertIsInstance(errors[0], access.PlanRestricted)
        self.assertEqual(TicketAttachment.objects.count(), 1)
        self.assertEqual(len([path for path in Path(media_root).rglob("*") if path.is_file()]), 1)

    def test_simultaneous_default_plan_changes_leave_one_default(self):
        Plan.objects.filter(pk=self.plan.pk).update(is_default=True)
        pro = Plan.objects.create(name="Pro", code="pro")
        business = Plan.objects.create(name="Business", code="business")

        # Both find the same previous default; the second then retries.
        meet = first_calls_meet(services._take_default, 2)
        with mock.patch.object(services, "_take_default", meet):
            outcomes = run_concurrently(
                lambda: services.update_plan(pro, {"is_default": True}, self.platform_admin),
                lambda: services.update_plan(business, {"is_default": True}, self.platform_admin),
            )

        self.assertEqual(failures(outcomes), [])
        final = Plan.objects.get(is_default=True)
        changes = PlatformAuditLog.objects.filter(action=AuditAction.DEFAULT_PLAN_CHANGED).order_by("pk")
        first_winner = changes[0].new_values["default_plan"]
        self.assertEqual(
            [(entry.previous_values["default_plan"], entry.new_values["default_plan"]) for entry in changes],
            [("limited", first_winner), (first_winner, final.code)],
        )
        self.assertEqual({first_winner, final.code}, {"pro", "business"})

    def test_registration_during_a_default_plan_change_gets_the_new_default(self):
        Plan.objects.filter(pk=self.plan.pk).update(is_default=True)
        pro = Plan.objects.create(name="Pro", code="pro")
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid()")
            registration_pid = cursor.fetchone()[0]
        observed = SimpleNamespace(blocked_by=[])
        switching = threading.Event()
        take_default = services._take_default

        def take_default_until_registration_waits(plan):
            # Holds the old default's row lock until the registration below
            # is seen waiting for it (PostgreSQL's pg_blocking_pids).
            previous = take_default(plan)
            switching.set()
            deadline = time.monotonic() + SAFETY_TIMEOUT_SECONDS
            with connection.cursor() as cursor:
                while not observed.blocked_by and time.monotonic() < deadline:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [registration_pid])
                    observed.blocked_by = cursor.fetchone()[0]
                    time.sleep(0.01)
            return previous

        def switch_default():
            try:
                services.update_plan(pro, {"is_default": True}, self.platform_admin)
            finally:
                connection.close()  # this thread's own connection

        with mock.patch.object(services, "_take_default", take_default_until_registration_waits):
            switcher = threading.Thread(target=switch_default)
            switcher.start()
            self.assertTrue(switching.wait(SAFETY_TIMEOUT_SECONDS), "The default plan change never started.")
            membership = organization_services.register_company(
                company_name="Beta Support",
                company_email="support@beta.com",
                admin_first_name="Nina",
                admin_last_name="Newman",
                admin_email="nina@beta.com",
                password=NEW_PASSWORD,
            )
            switcher.join(SAFETY_TIMEOUT_SECONDS)

        self.assertTrue(observed.blocked_by, "The registration never waited for the default plan change.")
        self.assertEqual(OrganizationSubscription.objects.get(organization=membership.organization).plan, pro)

    def test_simultaneous_assignments_create_one_subscription(self):
        other = Organization.objects.create(name="XYZ Solutions", email="support@xyz.com")
        second_admin = User.objects.create_superuser(email="ops@deskflow.test", password=PASSWORD)

        def assign(admin):
            def request():
                client = APIClient()
                client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(admin)}")
                data = {"organization": other.pk, "plan": self.plan.pk, "status": "ACTIVE", "billing_cycle": "NONE"}
                return client.post("/api/v1/platform/subscriptions/", data, format="json")

            return request

        hold = hold_transaction_after(services._lock_offered_plan)
        with mock.patch.object(services, "_lock_offered_plan", hold):
            outcomes = run_concurrently(assign(self.platform_admin), assign(second_admin))

        responses = sorted((response for response, _ in outcomes), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [201, 400])
        self.assertEqual(responses[1].json(), {"organization": [services.ALREADY_SUBSCRIBED]})
        self.assertEqual(OrganizationSubscription.objects.filter(organization=other).count(), 1)
        self.assertEqual(PlatformAuditLog.objects.filter(action=AuditAction.SUBSCRIPTION_ASSIGNED).count(), 1)

    def test_simultaneous_suspensions_record_one_change(self):
        hold = hold_transaction_after(services.record)
        with mock.patch.object(services, "record", hold):
            outcomes = run_concurrently(
                lambda: services.set_organization_active(self.organization, False, self.platform_admin),
                lambda: services.set_organization_active(self.organization, False, self.platform_admin),
            )

        self.assertEqual(failures(outcomes), [])
        self.assertEqual(sorted(changed for (_, changed), _ in outcomes), [False, True])
        self.assertEqual(PlatformAuditLog.objects.count(), 1)
        self.organization.refresh_from_db()
        self.assertFalse(self.organization.is_active)
