"""Plan limits and subscription access, enforced by the tenant APIs and services."""

import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import transaction
from django.utils import timezone

from apps.automation.models import CategoryAssignmentRule
from apps.automation.tests.helpers import AutomationTestCase
from apps.organizations.models import Invitation, InvitationStatus, Membership, MembershipRole
from apps.organizations.tests.helpers import PASSWORD
from apps.tickets.models import Category, Ticket, TicketComment, TicketStatus, TicketSubmission
from apps.tickets.tests.helpers import PDF, organization_url, public_url, upload

from .. import access
from ..models import Plan, SubscriptionStatus
from .helpers import PlatformTestCase

User = get_user_model()

NEW_TICKET = {"subject": "Cannot log in", "description": "The login page keeps reloading."}
NEW_PASSWORD = "An0ther-Str0ng-Pass!"


class QuotaTestCase(PlatformTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.plan = cls.create_plan("limited")
        cls.subscription = cls.subscribe(cls.abc, cls.plan)

    def set_limits(self, **fields):
        Plan.objects.filter(pk=self.plan.pk).update(**fields)

    def open_ticket(self, attachments=None):
        self.authenticate(self.abc_customer.user)
        if attachments is None:
            return self.client.post(public_url(self.abc, "tickets/"), NEW_TICKET, format="json")
        return self.client.post(
            public_url(self.abc, "tickets/"), {**NEW_TICKET, "attachments": attachments}, format="multipart"
        )

    def reply(self, ticket, attachments=None):
        self.authenticate(self.abc_customer.user)
        data = {"body": "More details"}
        if attachments is None:
            return self.client.post(public_url(self.abc, f"tickets/{ticket.number}/comments/"), data, format="json")
        return self.client.post(
            public_url(self.abc, f"tickets/{ticket.number}/comments/"),
            {**data, "attachments": attachments},
            format="multipart",
        )

    def accept(self, token):
        self.client.credentials()
        return self.client.post(
            "/api/v1/invitations/accept/",
            {
                "token": token,
                "first_name": "Nina",
                "last_name": "Newman",
                "password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
            format="json",
        )

    def submit_request(self):
        self.client.credentials()
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                public_url(self.abc, "ticket-submissions/"),
                {"email": "nina@example.com", "first_name": "Nina", "last_name": "Newman", **NEW_TICKET},
                format="json",
            )


class StaffLimitTests(QuotaTestCase):
    def setUp(self):
        super().setUp()
        self.set_limits(max_staff_members=3)  # ABC has two active employees
        self.authenticate(self.abc_admin.user)

    def test_pending_invitations_count_towards_the_limit(self):
        first = self.invite("one@example.com")
        self.assertEqual(first.status_code, 201)

        refused = self.invite("two@example.com")

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(
            refused.json(),
            {
                "detail": "Your plan allows 3 active staff members, counting pending invitations. "
                "Deactivate an employee or revoke an invitation first."
            },
        )
        self.assertEqual(Invitation.objects.count(), 1)
        invitation_url = organization_url(self.abc, f"invitations/{first.json()['id']}/")
        self.assertEqual(self.client.post(f"{invitation_url}resend/").status_code, 200)
        self.assertEqual(self.client.post(f"{invitation_url}revoke/").status_code, 200)
        self.assertEqual(self.invite("two@example.com").status_code, 201)

    def test_acceptance_checks_the_limit_again(self):
        self.invite()
        token = self.token_from_last_email()
        self.set_limits(max_staff_members=2)

        response = self.accept(token)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {"detail": "This organization's plan allows 2 active staff members, and all of them are in use."},
        )
        self.assertFalse(User.objects.filter(email="new.agent@example.com").exists())
        self.assertEqual(Invitation.objects.get().status, InvitationStatus.PENDING)

        self.set_limits(max_staff_members=3)
        self.assertEqual(self.accept(token).status_code, 201)

    def test_reactivation_is_limited_but_deactivation_is_not(self):
        self.set_limits(max_staff_members=2)
        members_url = organization_url(self.abc, "members/")

        self.assertEqual(self.client.post(f"{members_url}{self.abc_agent.pk}/deactivate/").status_code, 200)
        self.add_member(self.abc, "agent2@abc.com", MembershipRole.AGENT)

        response = self.client.post(f"{members_url}{self.abc_agent.pk}/reactivate/")

        self.assertEqual(response.status_code, 403)
        self.abc_agent.refresh_from_db()
        self.assertFalse(self.abc_agent.is_active)
        # Reactivating someone who is already active changes nothing, so it isn't refused.
        self.assertEqual(self.client.post(f"{members_url}{self.abc_admin.pk}/reactivate/").status_code, 200)

    def test_reactivation_counts_pending_invitations(self):
        self.set_limits(max_staff_members=2)
        members_url = organization_url(self.abc, "members/")
        self.client.post(f"{members_url}{self.abc_agent.pk}/deactivate/")
        self.assertEqual(self.invite().status_code, 201)  # the pending invitation holds the last seat

        response = self.client.post(f"{members_url}{self.abc_agent.pk}/reactivate/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {
                "detail": "Your plan allows 2 active staff members, counting pending invitations. "
                "Deactivate an employee or revoke an invitation first."
            },
        )
        invitation_url = organization_url(self.abc, f"invitations/{Invitation.objects.get().pk}/")
        self.assertEqual(self.client.post(f"{invitation_url}revoke/").status_code, 200)
        self.assertEqual(self.client.post(f"{members_url}{self.abc_agent.pk}/reactivate/").status_code, 200)

    def test_customers_do_not_count_as_staff(self):
        self.set_limits(max_staff_members=2)

        self.assertEqual(self.open_ticket().status_code, 201)
        self.assertEqual(Membership.objects.filter(organization=self.abc, role=MembershipRole.CUSTOMER).count(), 1)


class TicketLimitTests(QuotaTestCase):
    def test_monthly_limit_counts_tickets_since_the_start_of_the_month_in_utc(self):
        self.set_limits(max_monthly_tickets=1)
        last_month = self.create_ticket()
        Ticket.objects.filter(pk=last_month.pk).update(created_at=access.month_start() - timedelta(seconds=1))

        self.assertEqual(self.open_ticket().status_code, 201)
        refused = self.open_ticket()

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(
            refused.json(),
            {"detail": "This organization can't accept new tickets this month: it has reached its plan's monthly ticket limit."},
        )
        self.assertEqual(Ticket.objects.count(), 2)

    def test_visitor_requests_and_their_confirmation_respect_the_limit(self):
        self.set_limits(max_monthly_tickets=1)
        self.assertEqual(self.submit_request().status_code, 202)
        token = re.search(r"/confirm-request/([^/\s]+)/", mail.outbox[-1].body).group(1)
        self.create_ticket()

        confirmed = self.client.post(
            public_url(self.abc, "ticket-submissions/confirm/"),
            {"token": token, "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
            format="json",
        )

        self.assertEqual(confirmed.status_code, 403)
        # The account created on the way was rolled back with the ticket.
        self.assertFalse(User.objects.filter(email="nina@example.com").exists())
        self.assertIsNone(TicketSubmission.objects.get().confirmed_at)
        emails = len(mail.outbox)
        self.assertEqual(self.submit_request().status_code, 403)
        self.assertEqual((TicketSubmission.objects.count(), len(mail.outbox)), (1, emails))

    def test_empty_limits_are_unlimited_and_zero_allows_nothing(self):
        def can_create():
            try:
                with transaction.atomic():
                    access.ensure_can_create_ticket(self.abc.pk)
            except access.PlanRestricted:
                return False
            return True

        self.create_ticket()
        self.set_limits(max_monthly_tickets=None)
        self.assertTrue(can_create())
        self.set_limits(max_monthly_tickets=0)
        self.assertFalse(can_create())


class AttachmentLimitTests(QuotaTestCase):
    def test_storage_limit_refuses_files_that_would_exceed_it(self):
        self.set_limits(max_storage_bytes=len(PDF) + 10)
        self.assertEqual(self.open_ticket([upload()]).status_code, 201)
        ticket = Ticket.objects.get()

        refused = self.reply(ticket, [upload("second.pdf")])

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json(), {"detail": access.STORAGE_LIMIT_REACHED})
        self.assertEqual(len(self.stored_files()), 1)
        self.assertFalse(TicketComment.objects.exists())
        self.assertEqual(self.reply(ticket).status_code, 201)

    def test_plans_without_attachments_refuse_files_but_not_tickets(self):
        self.set_limits(attachments_enabled=False)

        refused = self.open_ticket([upload()])

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json(), {"detail": access.ATTACHMENTS_NOT_INCLUDED})
        self.assertEqual((Ticket.objects.count(), self.stored_files()), (0, []))
        self.assertEqual(self.open_ticket().status_code, 201)

    def test_zero_storage_allows_no_files(self):
        self.set_limits(max_storage_bytes=0)

        self.assertEqual(self.open_ticket([upload()]).status_code, 403)
        self.assertEqual(self.stored_files(), [])


class ReadOnlyTests(QuotaTestCase):
    def end_subscription(self, **fields):
        type(self.subscription).objects.filter(pk=self.subscription.pk).update(**fields)

    def test_ended_subscription_makes_the_organization_read_only(self):
        ticket = self.create_ticket()
        self.end_subscription(status=SubscriptionStatus.EXPIRED, ended_at=timezone.now())
        read_only = {"detail": access.READ_ONLY}

        self.assertEqual(self.open_ticket().json(), read_only)
        self.assertEqual(self.reply(ticket).json(), read_only)
        self.assertEqual(self.client.post(public_url(self.abc, f"tickets/{ticket.number}/close/")).status_code, 403)
        self.assertEqual(self.client.get(public_url(self.abc, f"tickets/{ticket.number}/")).status_code, 200)

        self.authenticate(self.abc_agent.user)
        staff_ticket_url = organization_url(self.abc, f"tickets/{ticket.number}/")
        self.assertEqual(self.client.patch(staff_ticket_url, {"status": "IN_PROGRESS"}, format="json").json(), read_only)
        self.assertEqual(self.client.post(f"{staff_ticket_url}comments/", {"body": "On it"}, format="json").status_code, 403)
        self.assertEqual(self.client.get(organization_url(self.abc, "tickets/")).status_code, 200)

        self.authenticate(self.abc_admin.user)
        self.assertEqual(self.client.post(organization_url(self.abc, "categories/"), {"name": "Billing"}, format="json").status_code, 403)
        self.assertEqual(
            self.client.patch(organization_url(self.abc, "automation/settings/"), {"sla_enabled": False}, format="json").status_code,
            403,
        )
        self.assertEqual(self.invite().json(), read_only)
        self.assertEqual(self.client.get(organization_url(self.abc, "usage/")).json()["allows_changes"], False)
        # Removing access still works, so a Company Admin can tidy up.
        self.assertEqual(self.client.post(organization_url(self.abc, f"members/{self.abc_agent.pk}/deactivate/")).status_code, 200)

        self.assertEqual(self.submit_request().json(), read_only)
        ticket.refresh_from_db()
        self.assertEqual((ticket.status, Ticket.objects.count(), Category.objects.count()), (TicketStatus.OPEN, 1, 0))

    def test_lapsed_trial_is_read_only_before_it_is_marked_expired(self):
        self.end_subscription(status=SubscriptionStatus.TRIAL, trial_ends_at=timezone.now() - timedelta(minutes=1))

        self.assertEqual(self.open_ticket().json(), {"detail": access.READ_ONLY})

    def test_cancellation_at_period_end_keeps_the_organization_working_until_then(self):
        period_end = timezone.now() + timedelta(days=3)
        self.end_subscription(
            status=SubscriptionStatus.CANCELLED,
            cancel_at_period_end=True,
            current_period_start=period_end - timedelta(days=30),
            current_period_end=period_end,
            ended_at=period_end,
        )

        self.assertEqual(self.open_ticket().status_code, 201)


class UsageTests(QuotaTestCase):
    def test_usage_shows_counts_next_to_the_limits(self):
        self.set_limits(max_staff_members=3, max_monthly_tickets=10, max_storage_bytes=5000, sla_enabled=False)
        self.open_ticket([upload()])
        self.authenticate(self.abc_admin.user)
        self.invite()

        usage = self.client.get(organization_url(self.abc, "usage/")).json()

        self.assertEqual((usage["has_subscription"], usage["allows_changes"]), (True, True))
        self.assertEqual(usage["staff_members"], {"used": 2, "pending_invitations": 1, "limit": 3})
        self.assertEqual(usage["monthly_tickets"], {"used": 1, "limit": 10})
        self.assertEqual(usage["storage_bytes"], {"used": len(PDF), "limit": 5000})
        self.assertEqual(usage["features"], {"attachments": True, "automation": True, "sla": False})


class PlanFeatureAutomationTests(AutomationTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.plan = Plan.objects.create(name="Limited", code="limited")
        cls.subscription = PlatformTestCase.subscribe(cls.abc, cls.plan)

    def set_features(self, **fields):
        Plan.objects.filter(pk=self.plan.pk).update(**fields)

    def test_category_assignment_needs_automation_in_the_plan(self):
        CategoryAssignmentRule.objects.create(organization=self.abc, category=self.billing, assignee=self.abc_agent)
        self.set_features(automation_enabled=False)

        self.assertIsNone(self.open_ticket(category=self.billing.pk).assigned_to)
        self.set_features(automation_enabled=True)
        self.assertEqual(self.open_ticket(category=self.billing.pk).assigned_to, self.abc_agent)

    def test_sla_deadlines_need_sla_in_the_plan(self):
        self.set_features(sla_enabled=False)

        sla = self.sla(self.open_ticket())

        self.assertIsNone(sla.first_response_due_at)
        self.assertIsNone(sla.resolution_due_at)

    def test_scheduled_sla_breaches_skip_plans_without_sla(self):
        ticket = self.open_ticket()
        self.make_due(ticket, "first_response_due_at")
        self.set_features(sla_enabled=False)

        self.run_automation()
        self.assertIsNone(self.sla(ticket).first_response_breached_at)

        self.set_features(sla_enabled=True)
        self.run_automation()
        self.assertIsNotNone(self.sla(ticket).first_response_breached_at)

    def test_scheduled_reminders_skip_plans_without_automation_and_ended_subscriptions(self):
        ticket = self.open_ticket()
        self.update(self.abc_agent, ticket, status=TicketStatus.WAITING_ON_CUSTOMER)
        self.make_due(ticket, "customer_reminder_due_at")
        self.set_features(automation_enabled=False)

        self.run_automation()
        self.assertIsNone(self.sla(ticket).customer_reminder_sent_at)

        self.set_features(automation_enabled=True)
        type(self.subscription).objects.filter(pk=self.subscription.pk).update(status=SubscriptionStatus.EXPIRED)
        self.run_automation()
        self.assertIsNone(self.sla(ticket).customer_reminder_sent_at)

        type(self.subscription).objects.filter(pk=self.subscription.pk).update(status=SubscriptionStatus.ACTIVE)
        self.run_automation()
        self.assertIsNotNone(self.sla(ticket).customer_reminder_sent_at)
