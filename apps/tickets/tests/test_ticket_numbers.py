from django.db import transaction

from apps.organizations.models import MembershipRole

from .helpers import TicketTestCase


class TicketNumberTests(TicketTestCase):
    def test_numbers_count_up_separately_for_each_organisation(self):
        xyz_customer = self.add_member(self.xyz, "customer@xyz.com", MembershipRole.CUSTOMER)

        abc_numbers = [self.create_ticket().number for _ in range(3)]
        xyz_number = self.create_ticket(customer=xyz_customer).number

        self.assertEqual(abc_numbers, [1, 2, 3])
        self.assertEqual(xyz_number, 1)

    def test_rolled_back_ticket_does_not_use_up_a_number(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.create_ticket()
            raise RuntimeError("Something failed after the ticket was inserted.")

        self.assertEqual(self.create_ticket().number, 1)
