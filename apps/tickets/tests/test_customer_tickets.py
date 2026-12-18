from django.contrib.auth import get_user_model

from apps.organizations.models import Membership, MembershipRole
from apps.organizations.tests.helpers import PASSWORD

from ..models import Category, Ticket, TicketComment, TicketEvent, TicketHistory, TicketStatus
from ..services import STAFF_CANNOT_SUBMIT, TICKET_CLOSED
from .helpers import TicketTestCase, organization_url, public_url

User = get_user_model()

NEW_TICKET = {"subject": "Printer offline", "description": "It stopped printing this morning."}


class CustomerTicketTestCase(TicketTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.billing = Category.objects.create(organization=cls.abc, name="Billing")
        cls.retired = Category.objects.create(organization=cls.abc, name="Retired", is_active=False)
        cls.xyz_category = Category.objects.create(organization=cls.xyz, name="XYZ")
        cls.dave = cls.add_member(cls.abc, "dave@abc.com", MembershipRole.CUSTOMER, "Dave", "Jones")

    def setUp(self):
        super().setUp()
        self.authenticate(self.abc_customer.user)

    def tickets_url(self, suffix="", organization=None):
        return public_url(organization or self.abc, f"tickets/{suffix}")


class CustomerTicketCreationTests(CustomerTicketTestCase):
    def test_first_ticket_creates_the_customer_membership(self):
        user = User.objects.create_user(email="eve@example.com", password=PASSWORD)
        self.authenticate(user)

        response = self.client.post(self.tickets_url(), {**NEW_TICKET, "category": self.billing.pk}, format="json")

        self.assertEqual(response.status_code, 201, response.content)
        membership = Membership.objects.get(user=user, organization=self.abc)
        self.assertEqual((membership.role, membership.is_active), (MembershipRole.CUSTOMER, True))
        ticket = Ticket.objects.get(number=response.json()["number"], organization=self.abc)
        self.assertEqual((ticket.customer, ticket.category, ticket.status), (membership, self.billing, "OPEN"))
        self.assertEqual(
            list(ticket.history.values_list("event", "new_value", "actor")),
            [(TicketEvent.CREATED, "OPEN", membership.pk)],
        )
        self.assertEqual(
            set(response.json()),
            {"number", "subject", "description", "status", "category", "created_at", "updated_at",
             "attachments", "comments"},
        )

    def test_existing_membership_is_reused_and_client_cannot_set_protected_fields(self):
        response = self.client.post(
            self.tickets_url(),
            {
                **NEW_TICKET,
                "status": "CLOSED",
                "priority": "URGENT",
                "assigned_to": self.abc_agent.pk,
                "organization": self.xyz.pk,
                "customer": self.dave.pk,
                "membership": self.dave.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        ticket = Ticket.objects.get()
        self.assertEqual(
            (ticket.organization, ticket.customer, ticket.status, ticket.priority, ticket.assigned_to),
            (self.abc, self.abc_customer, TicketStatus.OPEN, "MEDIUM", None),
        )
        self.assertEqual(Membership.objects.filter(user=self.abc_customer.user).count(), 1)

    def test_a_customer_elsewhere_becomes_a_customer_here_too(self):
        response = self.client.post(self.tickets_url(organization=self.xyz), NEW_TICKET, format="json")

        self.assertEqual(response.status_code, 201)
        memberships = Membership.objects.filter(user=self.abc_customer.user).order_by("pk")
        self.assertEqual([(m.organization, m.role) for m in memberships],
                         [(self.abc, "CUSTOMER"), (self.xyz, "CUSTOMER")])

    def test_staff_and_deactivated_customers_are_refused(self):
        for member in (self.abc_admin, self.abc_agent):
            with self.subTest(role=member.role):
                self.authenticate(member.user)
                response = self.client.post(self.tickets_url(), NEW_TICKET, format="json")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json(), {"detail": STAFF_CANNOT_SUBMIT})

        self.dave.is_active = False
        self.dave.save()
        self.authenticate(self.dave.user)
        response = self.client.post(self.tickets_url(), NEW_TICKET, format="json")
        self.assertEqual(response.status_code, 403)

        self.dave.refresh_from_db()
        self.assertFalse(self.dave.is_active)
        self.assertFalse(Ticket.objects.exists())
        self.assertEqual(self.abc_agent.role, Membership.objects.get(pk=self.abc_agent.pk).role)

    def test_validation(self):
        self.assertEqual(self.client.post(self.tickets_url(), {}, format="json").json(), {
            "subject": ["This field is required."], "description": ["This field is required."],
        })
        for category in (self.retired, self.xyz_category):
            with self.subTest(category=category.name):
                response = self.client.post(self.tickets_url(), {**NEW_TICKET, "category": category.pk}, format="json")
                self.assertEqual(response.json(), {"category": ["Select an active category of this organization."]})
        self.client.credentials()
        self.assertEqual(self.client.post(self.tickets_url(), NEW_TICKET, format="json").status_code, 401)
        self.assertFalse(Ticket.objects.exists())


class CustomerTicketAccessTests(CustomerTicketTestCase):
    def setUp(self):
        super().setUp()
        self.mine = self.create_ticket(subject="Mine")
        self.daves = self.create_ticket(self.dave, subject="Dave's")
        self.xyz_ticket = self.create_ticket(
            self.add_member(self.xyz, "customer@abc.com", MembershipRole.CUSTOMER), subject="Mine at XYZ"
        )

    def test_customers_see_only_their_own_tickets(self):
        with self.assertNumQueries(5):
            response = self.client.get(self.tickets_url())

        self.assertEqual([t["subject"] for t in response.json()["results"]], ["Mine"])
        self.assertEqual(self.client.get(self.tickets_url(f"{self.mine.number}/")).status_code, 200)
        for number in (self.daves.number, 99):
            self.assertEqual(self.client.get(self.tickets_url(f"{number}/")).status_code, 404)
            self.assertEqual(self.client.post(self.tickets_url(f"{number}/close/")).status_code, 404)
            self.assertEqual(self.client.get(self.tickets_url(f"{number}/comments/")).status_code, 404)
        # The XYZ ticket is #1 there; ABC's #1 is still only ABC's.
        self.assertEqual(
            self.client.get(self.tickets_url("1/", organization=self.xyz)).json()["subject"], "Mine at XYZ"
        )

    def test_list_filters_by_status_within_the_customers_own_tickets(self):
        resolved = self.create_ticket(subject="Resolved", status=TicketStatus.RESOLVED)
        self.create_ticket(self.dave, subject="Dave's resolved", status=TicketStatus.RESOLVED)

        response = self.client.get(self.tickets_url(), {"status": "RESOLVED"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual([t["number"] for t in response.json()["results"]], [resolved.number])
        open_tickets = self.client.get(self.tickets_url(), {"status": "OPEN"}).json()["results"]
        self.assertEqual([t["subject"] for t in open_tickets], ["Mine"])
        response = self.client.get(self.tickets_url(), {"status": "LOST"})
        self.assertEqual((response.status_code, response.json()), (400, {"status": ['"LOST" is not a valid choice.']}))

    def test_staff_and_outsiders_have_no_customer_view(self):
        for member in (self.abc_agent, self.xyz_admin):
            with self.subTest(email=member.user.email):
                self.authenticate(member.user)
                self.assertEqual(self.client.get(self.tickets_url()).status_code, 403)
                self.assertEqual(self.client.get(self.tickets_url(f"{self.mine.number}/")).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(self.tickets_url()).status_code, 401)

    def test_detail_hides_internal_notes_and_staff_only_fields(self):
        TicketComment.objects.create(ticket=self.mine, author=self.abc_agent, body="Please restart it.")
        TicketComment.objects.create(ticket=self.mine, author=self.abc_admin, body="SECRET note", is_internal=True)
        self.mine.assigned_to = self.abc_agent
        self.mine.save()

        response = self.client.get(self.tickets_url(f"{self.mine.number}/"))

        body = response.json()
        self.assertEqual(
            body["comments"],
            [{"id": body["comments"][0]["id"], "author_name": "Bob Agent", "from_support": True,
              "body": "Please restart it.", "created_at": body["comments"][0]["created_at"], "attachments": []}],
        )
        for hidden in (b"SECRET", b"agent@abc.com", b"priority", b"assigned_to", b"history", b"is_internal"):
            self.assertNotIn(hidden, response.content)
        listed = self.client.get(self.tickets_url(f"{self.mine.number}/comments/")).json()["results"]
        self.assertEqual([c["body"] for c in listed], ["Please restart it."])

    def test_deactivated_customer_loses_access(self):
        self.abc_customer.is_active = False
        self.abc_customer.save()

        self.assertEqual(self.client.get(self.tickets_url()).status_code, 403)
        self.assertEqual(self.client.get(self.tickets_url(f"{self.mine.number}/")).status_code, 403)


class CloseAndReopenTests(CustomerTicketTestCase):
    def status_history(self, ticket):
        return list(ticket.history.filter(event=TicketEvent.STATUS_CHANGED).values_list("old_value", "new_value"))

    def test_close_any_open_ticket_once(self):
        ticket = self.create_ticket(status=TicketStatus.WAITING_ON_CUSTOMER)

        response = self.client.post(self.tickets_url(f"{ticket.number}/close/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "CLOSED")
        again = self.client.post(self.tickets_url(f"{ticket.number}/close/"))
        self.assertEqual(again.json(), {"non_field_errors": ["This ticket is already closed."]})
        self.assertEqual(self.status_history(ticket), [("WAITING_ON_CUSTOMER", "CLOSED")])

    def test_only_resolved_tickets_can_be_reopened(self):
        resolved = self.create_ticket(status=TicketStatus.RESOLVED)
        self.assertEqual(self.client.post(self.tickets_url(f"{resolved.number}/reopen/")).json()["status"], "OPEN")
        self.assertEqual(self.status_history(resolved), [("RESOLVED", "OPEN")])

        for status, message in (
            (TicketStatus.CLOSED, TICKET_CLOSED),
            (TicketStatus.IN_PROGRESS, "Only resolved tickets can be reopened."),
        ):
            with self.subTest(status=status):
                ticket = self.create_ticket(status=status)
                response = self.client.post(self.tickets_url(f"{ticket.number}/reopen/"))
                self.assertEqual(response.json(), {"non_field_errors": [message]})
                ticket.refresh_from_db()
                self.assertEqual(ticket.status, status)

    def test_status_cannot_be_set_directly_by_customers(self):
        ticket = self.create_ticket(status=TicketStatus.CLOSED)
        url = self.tickets_url(f"{ticket.number}/")

        for method in (self.client.patch, self.client.put, self.client.delete):
            self.assertEqual(method(url, {"status": "OPEN"}, format="json").status_code, 405)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, TicketStatus.CLOSED)


class CommentTests(CustomerTicketTestCase):
    def staff_comments_url(self, ticket):
        return organization_url(ticket.organization, f"tickets/{ticket.number}/comments/")

    def customer_reply(self, ticket, body="Any news?", **extra):
        return self.client.post(self.tickets_url(f"{ticket.number}/comments/"), {"body": body, **extra}, format="json")

    def test_customer_reply_reopens_waiting_or_resolved_tickets(self):
        for status, expected in (
            (TicketStatus.WAITING_ON_CUSTOMER, TicketStatus.OPEN),
            (TicketStatus.RESOLVED, TicketStatus.OPEN),
            (TicketStatus.OPEN, TicketStatus.OPEN),
            (TicketStatus.IN_PROGRESS, TicketStatus.IN_PROGRESS),
        ):
            with self.subTest(status=status):
                ticket = self.create_ticket(status=status)
                response = self.customer_reply(ticket)

                self.assertEqual(response.status_code, 201, response.content)
                ticket.refresh_from_db()
                self.assertEqual(ticket.status, expected)
                changes = list(ticket.history.values_list("event", "old_value", "new_value", "actor"))
                if status == expected:
                    self.assertEqual(changes, [])
                else:
                    self.assertEqual(changes, [(TicketEvent.STATUS_CHANGED, status, "OPEN", self.abc_customer.pk)])

    def test_closed_tickets_need_a_new_ticket(self):
        ticket = self.create_ticket(status=TicketStatus.CLOSED)

        response = self.customer_reply(ticket)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"non_field_errors": [TICKET_CLOSED]})
        self.assertFalse(TicketComment.objects.exists())

    def test_author_comes_from_the_membership_and_customers_cannot_post_internal_notes(self):
        ticket = self.create_ticket()
        old_activity = ticket.updated_at

        response = self.customer_reply(ticket, is_internal=True, author=self.abc_admin.pk)

        comment = TicketComment.objects.get()
        self.assertEqual((comment.author, comment.is_internal), (self.abc_customer, False))
        self.assertEqual(response.json()["author_name"], "Carol Customer")
        self.assertFalse(response.json()["from_support"])
        ticket.refresh_from_db()
        self.assertGreater(ticket.updated_at, old_activity)

    def test_staff_post_replies_and_internal_notes(self):
        ticket = self.create_ticket(status=TicketStatus.WAITING_ON_CUSTOMER)
        self.authenticate(self.abc_agent.user)

        reply = self.client.post(self.staff_comments_url(ticket), {"body": "Restart it"}, format="json")
        note = self.client.post(
            self.staff_comments_url(ticket), {"body": "Known bug", "is_internal": True}, format="json"
        )

        self.assertEqual((reply.status_code, note.status_code), (201, 201))
        self.assertEqual(note.json()["is_internal"], True)
        self.assertEqual(note.json()["author"]["email"], "agent@abc.com")
        listed = self.client.get(self.staff_comments_url(ticket)).json()["results"]
        self.assertEqual([(c["body"], c["is_internal"]) for c in listed], [("Restart it", False), ("Known bug", True)])
        # Staff comments never change the status by themselves.
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, TicketStatus.WAITING_ON_CUSTOMER)
        # The customer sees only the reply.
        self.authenticate(self.abc_customer.user)
        customer_view = self.client.get(self.tickets_url(f"{ticket.number}/comments/")).json()["results"]
        self.assertEqual([c["body"] for c in customer_view], ["Restart it"])

    def test_comments_cannot_be_edited_deleted_or_added_across_organisations(self):
        ticket = self.create_ticket()
        self.customer_reply(ticket)
        comment = TicketComment.objects.get()
        url = self.tickets_url(f"{ticket.number}/comments/")

        self.assertEqual(self.client.patch(url, {"body": "edited"}, format="json").status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.assertEqual(self.client.patch(f"{url}{comment.pk}/", {"body": "edited"}).status_code, 404)
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.client.post(self.staff_comments_url(ticket), {"body": "x"}).status_code, 403)
        self.assertEqual(
            self.client.post(organization_url(self.xyz, f"tickets/{ticket.number}/comments/"), {"body": "x"}).status_code,
            404,
        )
        comment.refresh_from_db()
        self.assertEqual((comment.body, TicketComment.objects.count()), ("Any news?", 1))
        self.assertFalse(TicketHistory.objects.exclude(event=TicketEvent.CREATED).exists())
