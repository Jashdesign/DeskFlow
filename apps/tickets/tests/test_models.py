import re

from django.db import IntegrityError, transaction
from django.db.models import RestrictedError

from apps.organizations.models import Membership, MembershipRole

from ..models import (
    Category,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketEvent,
    TicketHistory,
    TicketPriority,
    TicketStatus,
    attachment_upload_path,
)
from .helpers import TicketTestCase


class TicketConstraintTests(TicketTestCase):
    def test_new_ticket_is_open_with_medium_priority(self):
        ticket = self.create_ticket()

        self.assertEqual(
            (ticket.number, ticket.status, ticket.priority),
            (1, TicketStatus.OPEN, TicketPriority.MEDIUM),
        )
        self.assertEqual(str(ticket), "#1 Cannot log in")

    def test_ticket_numbers_are_unique_within_an_organisation_only(self):
        xyz_customer = self.add_member(self.xyz, "customer@xyz.com", MembershipRole.CUSTOMER)
        self.create_ticket()

        self.assertEqual(self.create_ticket(customer=xyz_customer).number, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.create(
                organization=self.abc, number=1, customer=self.abc_customer, subject="Copy", description="-"
            )

    def test_database_rejects_invalid_values(self):
        ticket = self.create_ticket()
        valid = {"organization": self.abc, "customer": self.abc_customer, "subject": "-", "description": "-"}
        invalid_rows = {
            "number 0": lambda: Ticket.objects.create(**valid, number=0),
            "unknown status": lambda: Ticket.objects.create(**valid, number=2, status="DELETED"),
            "unknown priority": lambda: Ticket.objects.create(**valid, number=2, priority="CRITICAL"),
            "unknown history event": lambda: TicketHistory.objects.create(ticket=ticket, event="VIEWED"),
        }
        for case, create in invalid_rows.items():
            with self.subTest(case), self.assertRaises(IntegrityError), transaction.atomic():
                create()

    def test_category_names_are_unique_per_organisation_ignoring_case(self):
        Category.objects.create(organization=self.abc, name="Billing")

        Category.objects.create(organization=self.xyz, name="Billing")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Category.objects.create(organization=self.abc, name="BILLING")


class DeletionTests(TicketTestCase):
    def setUp(self):
        super().setUp()
        self.category = Category.objects.create(organization=self.abc, name="Billing")
        self.ticket = self.create_ticket(category=self.category, assigned_to=self.abc_agent)
        comment = TicketComment.objects.create(ticket=self.ticket, author=self.abc_agent, body="Looking into it.")
        TicketAttachment.objects.create(
            ticket=self.ticket,
            comment=comment,
            uploaded_by=self.abc_customer,
            file="ticket_attachments/1/0123456789abcdef0123456789abcdef.png",
            original_name="screenshot.png",
            content_type="image/png",
            size=2048,
        )
        TicketHistory.objects.create(
            ticket=self.ticket, actor=self.abc_agent, event=TicketEvent.CREATED, new_value="OPEN"
        )

    def test_category_in_use_cannot_be_deleted(self):
        unused = Category.objects.create(organization=self.abc, name="Shipping")

        with self.assertRaises(RestrictedError):
            self.category.delete()
        unused.delete()
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())

    def test_customers_and_comment_authors_cannot_be_deleted(self):
        for member in (self.abc_customer, self.abc_agent):
            with self.subTest(role=member.role), self.assertRaises(RestrictedError):
                member.user.delete()

        self.assertTrue(Ticket.objects.filter(pk=self.ticket.pk).exists())
        self.assertEqual(Membership.objects.filter(pk__in=[self.abc_customer.pk, self.abc_agent.pk]).count(), 2)

    def test_removing_an_assignee_unassigns_the_ticket_and_keeps_the_history(self):
        new_agent = self.add_member(self.abc, "new.agent@abc.com", MembershipRole.AGENT)
        Ticket.objects.filter(pk=self.ticket.pk).update(assigned_to=new_agent)
        change = TicketHistory.objects.create(
            ticket=self.ticket,
            actor=new_agent,
            event=TicketEvent.STATUS_CHANGED,
            old_value=TicketStatus.OPEN,
            new_value=TicketStatus.IN_PROGRESS,
        )

        new_agent.delete()

        self.ticket.refresh_from_db()
        change.refresh_from_db()
        self.assertIsNone(self.ticket.assigned_to)
        self.assertEqual((change.actor, change.old_value, change.new_value), (None, "OPEN", "IN_PROGRESS"))

    def test_deleting_an_organisation_removes_all_of_its_ticket_data(self):
        xyz_customer = self.add_member(self.xyz, "customer@xyz.com", MembershipRole.CUSTOMER)
        xyz_ticket = self.create_ticket(customer=xyz_customer)

        self.abc.delete()

        for model in (Category, TicketComment, TicketAttachment, TicketHistory):
            with self.subTest(model=model.__name__):
                self.assertFalse(model.objects.exists())
        self.assertEqual(list(Ticket.objects.all()), [xyz_ticket])
        self.assertFalse(Membership.objects.filter(organization_id=self.abc.pk).exists())


class AttachmentStorageTests(TicketTestCase):
    def test_stored_file_name_is_random_and_ignores_the_client_name(self):
        attachment = TicketAttachment(ticket=self.create_ticket())

        first = attachment_upload_path(attachment, "../../Quarterly Report.PDF")
        second = attachment_upload_path(attachment, "../../Quarterly Report.PDF")

        self.assertRegex(first, rf"^ticket_attachments/{self.abc.pk}/[0-9a-f]{{32}}\.pdf$")
        self.assertNotEqual(first, second)
        self.assertIsNone(re.search(r"Quarterly|\.\.", first))
