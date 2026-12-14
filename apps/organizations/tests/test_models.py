from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from ..models import SLUG_MAX_LENGTH, Membership, MembershipRole, Organization

User = get_user_model()


def create_organization(name):
    return Organization.objects.create(name=name, email="support@example.com")


class OrganizationSlugTests(TestCase):
    def test_slug_is_generated_from_the_name(self):
        organization = create_organization("ABC Technologies")

        self.assertEqual(organization.slug, "abc-technologies")
        self.assertEqual(str(organization), "ABC Technologies")

    def test_duplicate_names_get_numbered_suffixes(self):
        slugs = [create_organization("ABC Technologies").slug for _ in range(3)]

        self.assertEqual(slugs, ["abc-technologies", "abc-technologies-2", "abc-technologies-3"])

    def test_unusual_names_produce_url_friendly_slugs(self):
        cases = [
            ("  Café Ünïcode & Co.!! ", "cafe-unicode-co"),
            ("!!!", "organization"),
            ("株式会社", "organization-2"),
        ]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(create_organization(name).slug, expected)

    def test_long_names_are_truncated_including_the_suffix(self):
        name = "Very Long Company Name " * 10
        first = create_organization(name)
        second = create_organization(name)

        self.assertLessEqual(len(first.slug), SLUG_MAX_LENGTH)
        self.assertLessEqual(len(second.slug), SLUG_MAX_LENGTH)
        self.assertTrue(second.slug.endswith("-2"))
        self.assertNotIn("--", second.slug)

    def test_reserved_slugs_are_never_generated(self):
        cases = [("Register", "register-2"), ("Verify Email", "verify-email-2"), ("App", "app-2")]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(create_organization(name).slug, expected)

    def test_renaming_keeps_the_existing_slug(self):
        organization = create_organization("ABC Technologies")

        organization.name = "ABC Tech Global"
        organization.save()

        organization.refresh_from_db()
        self.assertEqual(organization.slug, "abc-technologies")

    def test_database_rejects_duplicate_slugs(self):
        create_organization("ABC Technologies")
        duplicate = Organization(name="Other", email="other@example.com", slug="abc-technologies")

        with self.assertRaises(IntegrityError), transaction.atomic():
            duplicate.save()


class MembershipTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="jane@example.com", password="Str0ng-Pass!")
        self.acme = create_organization("Acme")
        self.globex = create_organization("Globex")

    def test_user_can_have_different_roles_in_different_organisations(self):
        Membership.objects.create(user=self.user, organization=self.acme, role=MembershipRole.ADMIN)
        Membership.objects.create(user=self.user, organization=self.globex, role=MembershipRole.CUSTOMER)

        roles = dict(self.user.memberships.values_list("organization__slug", "role"))
        self.assertEqual(roles, {"acme": "ADMIN", "globex": "CUSTOMER"})
        self.assertEqual(self.acme.memberships.get().user, self.user)

    def test_organisation_can_have_members_with_each_role(self):
        for index, role in enumerate(MembershipRole):
            user = User.objects.create_user(email=f"member{index}@example.com")
            membership = Membership.objects.create(user=user, organization=self.acme, role=role)
            self.assertTrue(membership.is_active)

        self.assertEqual(
            sorted(self.acme.memberships.values_list("role", flat=True)),
            ["ADMIN", "AGENT", "CUSTOMER"],
        )

    def test_duplicate_membership_is_rejected_even_with_another_role(self):
        Membership.objects.create(user=self.user, organization=self.acme, role=MembershipRole.AGENT)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.create(user=self.user, organization=self.acme, role=MembershipRole.ADMIN)

    def test_database_rejects_roles_outside_the_choices(self):
        self.assertNotIn("SUPER_ADMIN", MembershipRole.values)

        for role in ("SUPER_ADMIN", ""):
            with self.subTest(role=role), self.assertRaises(IntegrityError), transaction.atomic():
                Membership.objects.create(user=self.user, organization=self.acme, role=role)

    def test_str_shows_user_organisation_and_role(self):
        membership = Membership.objects.create(
            user=self.user, organization=self.acme, role=MembershipRole.AGENT
        )
        self.assertEqual(str(membership), "jane@example.com - Acme (Support Agent)")
