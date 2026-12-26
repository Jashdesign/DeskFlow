"""Shared setup for the platform administration tests."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.organizations.tests.helpers import PASSWORD
from apps.tickets.tests.helpers import TicketTestCase

from ..models import OrganizationSubscription, Plan, SubscriptionStatus

User = get_user_model()


def platform_url(suffix=""):
    return f"/api/v1/platform/{suffix}"


class PlatformTestCase(TicketTestCase):
    """
    TicketTestCase's organisations, members and ticket helpers, plus a
    Platform Admin (an active superuser) and a staff-only account.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.platform_admin = User.objects.create_superuser(email="root@deskflow.test", password=PASSWORD)
        cls.staff_only = User.objects.create_user(email="staff@deskflow.test", password=PASSWORD, is_staff=True)

    @staticmethod
    def create_plan(code="starter", **fields):
        fields.setdefault("name", code.title())
        return Plan.objects.create(code=code, **fields)

    @staticmethod
    def subscribe(organization, plan, status=SubscriptionStatus.ACTIVE, **fields):
        now = timezone.now()
        fields.setdefault("starts_at", now - timedelta(days=1))
        if status == SubscriptionStatus.TRIAL:
            fields.setdefault("trial_ends_at", now + timedelta(days=14))
        if status == SubscriptionStatus.PAST_DUE:
            fields.setdefault("grace_period_ends_at", now + timedelta(days=7))
        return OrganizationSubscription.objects.create(organization=organization, plan=plan, status=status, **fields)

    def as_platform_admin(self):
        self.authenticate(self.platform_admin)
