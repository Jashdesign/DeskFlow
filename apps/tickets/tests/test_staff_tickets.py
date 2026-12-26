from datetime import timedelta

from django.utils import timezone

from apps.organizations.models import MembershipRole

from ..models import (
    Category,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketEvent,
    TicketHistory,
    TicketPriority,
    TicketStatus,
)
from .helpers import TicketTestCase, organization_url


def tickets_url(organization, suffix=""):
    return organization_url(organization, f"tickets/{suffix}")


class StaffTicketTestCase(TicketTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.billing = Category.objects.create(organization=cls.abc, name="Billing")
        cls.retired = Category.objects.create(organization=cls.abc, name="Retired", is_active=False)
        cls.xyz_category = Category.objects.create(organization=cls.xyz, name="XYZ billing")
        cls.dave = cls.add_member(cls.abc, "dave@abc.com", MembershipRole.CUSTOMER, "Dave", "Jones")
        cls.xyz_customer = cls.add_member(cls.xyz, "customer@xyz.com", MembershipRole.CUSTOMER)

    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_agent.user)

    def patch(self, ticket, data):
        return self.client.patch(tickets_url(ticket.organization, f"{ticket.number}/"), data, format="json")


class StaffTicketListTests(StaffTicketTestCase):
    def setUp(self):
        super().setUp()
        self.login = self.create_ticket(subject="Cannot log in")
        self.invoice = self.create_ticket(
            self.dave, subject="Wrong invoice", category=self.billing, priority=TicketPriority.HIGH,
            assigned_to=self.abc_agent, status=TicketStatus.IN_PROGRESS,
        )
        self.refund = self.create_ticket(subject="Refund please", assigned_to=self.abc_admin)
        self.foreign = self.create_ticket(self.xyz_customer, subject="XYZ problem")

    def numbers(self, query=""):
        response = self.client.get(tickets_url(self.abc) + query)
        self.assertEqual(response.status_code, 200, response.content)
        return [ticket["number"] for ticket in response.json()["results"]]

    def test_lists_the_organisations_tickets_by_latest_activity(self):
        # The oldest ticket just had activity, so it comes first.
        Ticket.objects.filter(pk=self.login.pk).update(updated_at=timezone.now() + timedelta(minutes=5))

        # Organisation, user (JWT), membership, count and one page: no query per ticket.
        with self.assertNumQueries(5):
            response = self.client.get(tickets_url(self.abc))

        body = response.json()
        self.assertEqual([t["number"] for t in body["results"]], [1, 3, 2])
        self.assertEqual(body["count"], 3)
        invoice = body["results"][2]
        self.assertEqual(
            {key: invoice[key] for key in ("subject", "status", "priority", "category")},
            {"subject": "Wrong invoice", "status": "IN_PROGRESS", "priority": "HIGH",
             "category": {"id": self.billing.pk, "name": "Billing"}},
        )
        self.assertEqual(
            invoice["customer"],
            {"id": self.dave.pk, "email": "dave@abc.com", "first_name": "Dave", "last_name": "Jones"},
        )
        self.assertEqual(invoice["assigned_to"]["email"], "agent@abc.com")
        self.assertNotIn("description", invoice)

    def test_filters_and_search(self):
        cases = [
            ("?status=IN_PROGRESS", [2]),
            ("?priority=MEDIUM", [3, 1]),
            (f"?category={self.billing.pk}", [2]),
            (f"?assigned_to={self.abc_agent.pk}", [2]),
            ("?unassigned=true", [1]),
            ("?unassigned=false", [3, 2]),
            ("?search=invoice", [2]),
            ("?search=dave jones", [2]),
            ("?search=CUSTOMER@ABC", [3, 1]),
            ("?status=OPEN&unassigned=false", [3]),
            # Another organisation's IDs simply match nothing.
            (f"?category={self.xyz_category.pk}", []),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(self.numbers(query), expected)

    def test_invalid_filters_are_rejected(self):
        for query, field in (
            ("?status=LOST", "status"),
            ("?priority=CRITICAL", "priority"),
            ("?category=abc", "category"),
            ("?assigned_to=0", "assigned_to"),
            ("?unassigned=maybe", "unassigned"),
            (f"?assigned_to={self.abc_agent.pk}&unassigned=true", "non_field_errors"),
        ):
            with self.subTest(query=query):
                response = self.client.get(tickets_url(self.abc) + query)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.json()), [field])

    def test_only_active_staff_of_the_organisation_have_access(self):
        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.client.get(tickets_url(self.abc)).status_code, 403)
        self.assertEqual(self.client.get(tickets_url(self.abc, "1/")).status_code, 403)

        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.client.get(tickets_url(self.abc)).status_code, 403)
        # XYZ's own queue never shows ABC tickets.
        self.assertEqual(
            [t["subject"] for t in self.client.get(tickets_url(self.xyz)).json()["results"]], ["XYZ problem"]
        )

        self.client.credentials()
        self.assertEqual(self.client.get(tickets_url(self.abc)).status_code, 401)

    def test_deactivated_employee_loses_access_but_keeps_assignments(self):
        self.authenticate(self.abc_admin.user)
        self.client.post(organization_url(self.abc, f"members/{self.abc_agent.pk}/deactivate/"))

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.assigned_to, self.abc_agent)
        self.assertEqual(self.numbers(f"?assigned_to={self.abc_agent.pk}"), [2])
        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.client.get(tickets_url(self.abc)).status_code, 403)


class StaffTicketDetailTests(StaffTicketTestCase):
    def test_shows_everything_including_internal_notes(self):
        ticket = self.create_ticket(category=self.billing, assigned_to=self.abc_agent)
        TicketAttachment.objects.create(
            ticket=ticket, uploaded_by=self.abc_customer, file="ticket_attachments/x/a.pdf",
            original_name="screenshot.pdf", content_type="application/pdf", size=10,
        )
        reply = TicketComment.objects.create(ticket=ticket, author=self.abc_agent, body="Try again")
        note = TicketComment.objects.create(ticket=ticket, author=self.abc_admin, body="VIP", is_internal=True)
        TicketAttachment.objects.create(
            ticket=ticket, comment=note, uploaded_by=self.abc_admin, file="ticket_attachments/x/b.txt",
            original_name="notes.txt", content_type="text/plain", size=3,
        )

        # Organisation, user, membership, ticket, comments, their files, ticket files.
        with self.assertNumQueries(7):
            response = self.client.get(tickets_url(self.abc, f"{ticket.number}/"))

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["description"], "The login page keeps reloading.")
        self.assertEqual(body["customer"]["email"], "customer@abc.com")
        self.assertEqual([a["original_name"] for a in body["attachments"]], ["screenshot.pdf"])
        self.assertEqual(
            [(c["id"], c["is_internal"], c["author"]["email"]) for c in body["comments"]],
            [(reply.pk, False, "agent@abc.com"), (note.pk, True, "admin@abc.com")],
        )
        self.assertEqual([a["original_name"] for a in body["comments"][1]["attachments"]], ["notes.txt"])
        # Storage paths are never exposed.
        self.assertNotIn("ticket_attachments", response.content.decode())

    def test_ticket_numbers_resolve_within_the_url_organisation_only(self):
        abc_ticket = self.create_ticket(subject="ABC #1")
        self.create_ticket(self.xyz_customer, subject="XYZ #1")
        xyz_second = self.create_ticket(self.xyz_customer, subject="XYZ #2")

        self.assertEqual(self.client.get(tickets_url(self.abc, "1/")).json()["subject"], "ABC #1")
        self.assertEqual(self.client.get(tickets_url(self.abc, f"{xyz_second.number}/")).status_code, 404)
        self.assertEqual(self.patch(abc_ticket, {"status": "CLOSED"}).status_code, 200)
        self.assertEqual(self.client.patch(tickets_url(self.abc, "2/"), {"status": "CLOSED"}).status_code, 404)
        xyz_second.refresh_from_db()
        self.assertEqual(xyz_second.status, TicketStatus.OPEN)


class StaffTicketUpdateTests(StaffTicketTestCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.create_ticket()

    def history(self):
        return list(
            TicketHistory.objects.filter(ticket=self.ticket)
            .order_by("pk")
            .values_list("event", "old_value", "new_value", "actor")
        )

    def test_changes_are_saved_and_recorded_once(self):
        response = self.patch(
            self.ticket,
            {"status": "IN_PROGRESS", "priority": "URGENT", "category": self.billing.pk, "assigned_to": self.abc_agent.pk},
        )

        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual((body["status"], body["priority"]), ("IN_PROGRESS", "URGENT"))
        self.assertEqual(body["assigned_to"]["id"], self.abc_agent.pk)
        self.assertEqual(body["category"], {"id": self.billing.pk, "name": "Billing"})
        agent = self.abc_agent.pk
        expected = [
            (TicketEvent.STATUS_CHANGED, "OPEN", "IN_PROGRESS", agent),
            (TicketEvent.PRIORITY_CHANGED, "MEDIUM", "URGENT", agent),
            (TicketEvent.CATEGORY_CHANGED, "", "Billing", agent),
            (TicketEvent.ASSIGNEE_CHANGED, "", "Bob Agent", agent),
        ]
        self.assertEqual(self.history(), expected)

        # Sending the same values again changes and records nothing.
        updated_at = Ticket.objects.get(pk=self.ticket.pk).updated_at
        self.patch(self.ticket, {"status": "IN_PROGRESS", "priority": "URGENT", "assigned_to": self.abc_agent.pk})
        self.assertEqual(self.history(), expected)
        self.assertEqual(Ticket.objects.get(pk=self.ticket.pk).updated_at, updated_at)

    def test_unassigning_reassigning_and_removing_the_category(self):
        self.patch(self.ticket, {"assigned_to": self.abc_agent.pk, "category": self.billing.pk})
        self.authenticate(self.abc_admin.user)

        self.assertEqual(self.patch(self.ticket, {"assigned_to": self.abc_admin.pk}).status_code, 200)
        response = self.patch(self.ticket, {"assigned_to": None, "category": None})

        self.assertEqual((response.json()["assigned_to"], response.json()["category"]), (None, None))
        self.assertEqual(
            self.history()[2:],
            [
                (TicketEvent.ASSIGNEE_CHANGED, "Bob Agent", "Alice Admin", self.abc_admin.pk),
                (TicketEvent.CATEGORY_CHANGED, "Billing", "", self.abc_admin.pk),
                (TicketEvent.ASSIGNEE_CHANGED, "Alice Admin", "", self.abc_admin.pk),
            ],
        )

    def test_staff_can_set_any_status(self):
        for status in ("CLOSED", "OPEN", "WAITING_ON_CUSTOMER", "RESOLVED"):
            with self.subTest(status=status):
                self.assertEqual(self.patch(self.ticket, {"status": status}).json()["status"], status)

    def test_assignee_must_be_an_active_employee_of_the_organisation(self):
        inactive_agent = self.add_member(self.abc, "gone@abc.com", MembershipRole.AGENT, is_active=False)
        disabled_agent = self.add_member(self.abc, "disabled@abc.com", MembershipRole.AGENT)
        disabled_agent.user.is_active = False
        disabled_agent.user.save()

        for membership in (self.abc_customer, self.xyz_admin, inactive_agent, disabled_agent):
            with self.subTest(email=membership.user.email):
                response = self.patch(self.ticket, {"assigned_to": membership.pk})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(),
                    {"assigned_to": ["Select an active Company Admin or Support Agent of this organization."]},
                )
        self.assertEqual(self.patch(self.ticket, {"assigned_to": 999999}).status_code, 400)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.assigned_to)

    def test_category_must_be_active_and_belong_to_the_organisation(self):
        for category in (self.retired, self.xyz_category):
            with self.subTest(category=category.name):
                response = self.patch(self.ticket, {"category": category.pk})
                self.assertEqual(response.json(), {"category": ["Select an active category of this organization."]})

    def test_invalid_values_and_protected_fields(self):
        self.assertEqual(list(self.patch(self.ticket, {"status": "DONE"}).json()), ["status"])
        self.assertEqual(list(self.patch(self.ticket, {"priority": "CRITICAL"}).json()), ["priority"])

        response = self.patch(
            self.ticket,
            {
                "number": 99,
                "organization": self.xyz.pk,
                "customer": self.dave.pk,
                "created_at": "2020-01-01T00:00:00Z",
                "subject": "Changed",
            },
        )

        self.assertEqual(response.status_code, 200)
        ticket = Ticket.objects.get(pk=self.ticket.pk)
        self.assertEqual(
            (ticket.number, ticket.organization, ticket.customer, ticket.created_at, ticket.subject),
            (1, self.abc, self.abc_customer, self.ticket.created_at, "Cannot log in"),
        )
        self.assertEqual(self.history(), [])

    def test_customers_and_other_organisations_cannot_update(self):
        for member in (self.abc_customer, self.xyz_admin):
            with self.subTest(email=member.user.email):
                self.authenticate(member.user)
                self.assertEqual(self.patch(self.ticket, {"status": "CLOSED"}).status_code, 403)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, TicketStatus.OPEN)


class TicketHistoryEndpointTests(StaffTicketTestCase):
    def history_url(self, ticket):
        return tickets_url(ticket.organization, f"{ticket.number}/history/")

    def test_lists_entries_oldest_first_and_keeps_snapshots(self):
        # The customer endpoint records the CREATED entry, as in real use.
        self.authenticate(self.abc_customer.user)
        number = self.client.post(
            f"/api/v1/public/{self.abc.slug}/tickets/",
            {"subject": "Broken", "description": "It broke."},
            format="json",
        ).json()["number"]
        ticket = Ticket.objects.get(organization=self.abc, number=number)
        self.authenticate(self.abc_admin.user)
        # Without a name, history records the employee's email address.
        temp_agent = self.add_member(self.abc, "temp@abc.com", MembershipRole.AGENT)
        self.patch(ticket, {"assigned_to": temp_agent.pk, "category": self.billing.pk})
        # Related rows change afterwards: the history text doesn't.
        self.billing.name = "Payments"
        self.billing.save()
        self.patch(ticket, {"assigned_to": None})
        temp_agent.delete()

        response = self.client.get(self.history_url(ticket))

        self.assertEqual(response.status_code, 200)
        entries = response.json()["results"]
        self.assertEqual(
            [(e["event"], e["old_value"], e["new_value"]) for e in entries],
            [
                ("CREATED", "", "OPEN"),
                ("CATEGORY_CHANGED", "", "Billing"),
                ("ASSIGNEE_CHANGED", "", "temp@abc.com"),
                ("ASSIGNEE_CHANGED", "temp@abc.com", ""),
            ],
        )
        self.assertEqual(entries[0]["actor"]["email"], "customer@abc.com")
        self.assertEqual(entries[1]["actor"]["email"], "admin@abc.com")

    def test_only_staff_of_the_organisation_can_read_it(self):
        ticket = self.create_ticket()

        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.client.get(self.history_url(ticket)).status_code, 403)
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.client.get(self.history_url(ticket)).status_code, 403)
        self.assertEqual(self.client.get(tickets_url(self.xyz, f"{ticket.number}/history/")).status_code, 404)
        # Append-only: the API offers no way to change or remove entries.
        self.authenticate(self.abc_admin.user)
        self.assertEqual(self.client.post(self.history_url(ticket)).status_code, 405)
        self.assertEqual(self.client.delete(self.history_url(ticket)).status_code, 405)
