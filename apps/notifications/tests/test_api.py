import itertools

from apps.organizations.models import MembershipRole
from apps.tickets.tests.helpers import organization_url, public_url

from ..models import Notification, NotificationEvent, NotificationPreference
from .helpers import NotificationTestCase

KEYS = itertools.count()


def staff_url(organization, suffix=""):
    return organization_url(organization, f"notifications/{suffix}")


def customer_url(organization, suffix=""):
    return public_url(organization, f"notifications/{suffix}")


class NotificationAPITestCase(NotificationTestCase):
    def add(self, recipient, title="Something happened", **fields):
        return Notification.objects.create(
            recipient=recipient,
            event_type=NotificationEvent.TICKET_CREATED,
            title=title,
            message="Details.",
            idempotency_key=f"test:{next(KEYS)}",
            **fields,
        )

    def titles(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        return [notification["title"] for notification in response.json()["results"]]


class NotificationListTests(NotificationAPITestCase):
    def test_lists_my_notifications_newest_first_with_safe_fields(self):
        ticket = self.create_ticket()
        older = self.add(self.abc_agent, "Older", ticket=ticket)
        self.add(self.abc_agent, "Newer")
        self.add(self.abc_admin, "A colleague's")
        self.add(self.abc_agent, "Email only", in_app=False)
        self.authenticate(self.abc_agent.user)

        response = self.client.get(staff_url(self.abc))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)
        results = response.json()["results"]
        self.assertEqual([result["title"] for result in results], ["Newer", "Older"])
        self.assertEqual(
            set(results[1]),
            {"id", "event_type", "title", "message", "ticket_number", "is_read", "read_at", "created_at"},
        )
        self.assertEqual(
            (results[1]["id"], results[1]["ticket_number"], results[0]["ticket_number"]), (older.pk, 1, None)
        )

    def test_each_membership_sees_only_its_own_organisation(self):
        # Alice administers ABC and is a customer of XYZ.
        alice_at_xyz = self.add_member(self.xyz, "admin@abc.com", MembershipRole.CUSTOMER)
        self.add(self.abc_admin, "ABC news")
        self.add(alice_at_xyz, "XYZ news")
        self.authenticate(self.abc_admin.user)

        self.assertEqual(self.titles(staff_url(self.abc)), ["ABC news"])
        self.assertEqual(self.titles(customer_url(self.xyz)), ["XYZ news"])
        # Each endpoint needs the matching role in that organisation.
        self.assertEqual(self.client.get(customer_url(self.abc)).status_code, 403)
        self.assertEqual(self.client.get(staff_url(self.xyz)).status_code, 403)

    def test_customers_use_the_portal_endpoint(self):
        self.add(self.abc_customer, "Your ticket")
        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.titles(customer_url(self.abc)), ["Your ticket"])
        self.assertEqual(self.client.get(staff_url(self.abc)).status_code, 403)

        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.client.get(customer_url(self.abc)).status_code, 403)

        self.client.credentials()
        self.assertEqual(self.client.get(staff_url(self.abc)).status_code, 401)
        self.assertEqual(self.client.get(customer_url(self.abc)).status_code, 401)

    def test_twenty_per_page(self):
        for number in range(25):
            self.add(self.abc_agent, f"Notification {number}")
        self.authenticate(self.abc_agent.user)

        first = self.client.get(staff_url(self.abc)).json()
        second = self.client.get(staff_url(self.abc) + "?page=2").json()

        self.assertEqual((first["count"], len(first["results"]), len(second["results"])), (25, 20, 5))
        self.assertEqual(first["results"][0]["title"], "Notification 24")
        self.assertEqual(second["results"][-1]["title"], "Notification 0")


class NotificationReadTests(NotificationAPITestCase):
    def test_unread_count_and_marking_one_as_read(self):
        first = self.add(self.abc_agent)
        self.add(self.abc_agent)
        self.add(self.abc_agent, in_app=False)
        self.add(self.abc_admin)
        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.client.get(staff_url(self.abc, "unread-count/")).json(), {"unread_count": 2})

        response = self.client.post(staff_url(self.abc, f"{first.pk}/read/"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["is_read"])
        read_at = response.json()["read_at"]
        self.assertIsNotNone(read_at)
        # Marking it again keeps the first read time.
        self.assertEqual(self.client.post(staff_url(self.abc, f"{first.pk}/read/")).json()["read_at"], read_at)
        self.assertEqual(self.client.get(staff_url(self.abc, "unread-count/")).json(), {"unread_count": 1})

    def test_other_peoples_notifications_are_not_found(self):
        colleagues = self.add(self.abc_admin)
        bob_at_xyz = self.add_member(self.xyz, "agent@abc.com", MembershipRole.CUSTOMER)
        his_other_organisations = self.add(bob_at_xyz)
        self.authenticate(self.abc_agent.user)

        for notification in (colleagues, his_other_organisations):
            with self.subTest(notification=notification.recipient):
                response = self.client.post(staff_url(self.abc, f"{notification.pk}/read/"))
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {"detail": "No Notification matches the given query."})
        self.assertFalse(Notification.objects.filter(is_read=True).exists())
        self.assertEqual(self.client.post(staff_url(self.abc, "999999/read/")).status_code, 404)

    def test_read_all_changes_only_my_notifications_in_this_organisation(self):
        mine = [self.add(self.abc_agent) for _ in range(3)]
        bob_at_xyz = self.add_member(self.xyz, "agent@abc.com", MembershipRole.CUSTOMER)
        elsewhere = self.add(bob_at_xyz)
        colleagues = self.add(self.abc_admin)
        self.authenticate(self.abc_agent.user)

        response = self.client.post(staff_url(self.abc, "read-all/"))

        self.assertEqual(response.json(), {"updated": 3})
        self.assertEqual(Notification.objects.filter(pk__in=[n.pk for n in mine], is_read=True).count(), 3)
        self.assertFalse(Notification.objects.filter(pk__in=[elsewhere.pk, colleagues.pk], is_read=True).exists())
        self.assertEqual(self.client.post(staff_url(self.abc, "read-all/")).json(), {"updated": 0})


class NotificationPreferenceTests(NotificationTestCase):
    def staff_preferences(self, organization):
        return organization_url(organization, "notification-preferences/")

    def customer_preferences(self, organization):
        return public_url(organization, "notification-preferences/")

    def test_both_channels_are_on_by_default(self):
        self.authenticate(self.abc_agent.user)

        response = self.client.get(self.staff_preferences(self.abc))

        self.assertEqual(response.json(), {"in_app_enabled": True, "email_enabled": True})
        self.assertFalse(NotificationPreference.objects.exists())

    def test_members_change_only_their_own_membership(self):
        bob_at_xyz = self.add_member(self.xyz, "agent@abc.com", MembershipRole.CUSTOMER)
        self.authenticate(self.abc_agent.user)

        # Fields other than the two channels (such as a membership) are ignored.
        response = self.client.patch(
            self.staff_preferences(self.abc),
            {"email_enabled": False, "membership": self.abc_admin.pk, "id": 99},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"in_app_enabled": True, "email_enabled": False})
        # His customer membership at XYZ keeps its own settings.
        self.assertEqual(
            self.client.get(self.customer_preferences(self.xyz)).json(), {"in_app_enabled": True, "email_enabled": True}
        )
        self.client.patch(self.customer_preferences(self.xyz), {"in_app_enabled": False}, format="json")

        self.assertEqual(
            sorted(NotificationPreference.objects.values_list("membership", "in_app_enabled", "email_enabled")),
            sorted([(self.abc_agent.pk, True, False), (bob_at_xyz.pk, False, True)]),
        )

    def test_invalid_values_are_rejected(self):
        self.authenticate(self.abc_customer.user)

        response = self.client.patch(self.customer_preferences(self.abc), {"email_enabled": "sometimes"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"email_enabled": ["Must be a valid boolean."]})
        self.assertFalse(NotificationPreference.objects.filter(email_enabled=False).exists())

    def test_each_endpoint_needs_the_matching_membership(self):
        self.authenticate(self.abc_customer.user)
        self.assertEqual(self.client.patch(self.staff_preferences(self.abc), {}, format="json").status_code, 403)
        self.authenticate(self.abc_agent.user)
        self.assertEqual(self.client.get(self.customer_preferences(self.abc)).status_code, 403)
        self.authenticate(self.xyz_admin.user)
        self.assertEqual(self.client.get(self.staff_preferences(self.abc)).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(self.staff_preferences(self.abc)).status_code, 401)
