from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import get_hasher, identify_hasher
from django.db import IntegrityError, transaction
from django.test import TestCase

User = get_user_model()

PASSWORD = "Str0ng-Test-Passw0rd!"


class UserModelConfigurationTests(TestCase):
    def test_auth_user_model_points_to_accounts_user(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.User")
        self.assertEqual(User._meta.label, "accounts.User")

    def test_email_is_the_login_field_and_username_is_removed(self):
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertEqual(User.REQUIRED_FIELDS, [])
        field_names = {field.name for field in User._meta.get_fields()}
        self.assertNotIn("username", field_names)
        self.assertTrue(User._meta.get_field("email").unique)

    def test_builtin_auth_and_permission_fields_are_kept(self):
        field_names = {field.name for field in User._meta.get_fields()}
        for name in (
            "password", "first_name", "last_name", "is_active", "is_staff",
            "is_superuser", "groups", "user_permissions", "last_login",
            "date_joined",
        ):
            self.assertIn(name, field_names)


class UserManagerTests(TestCase):
    def test_create_user(self):
        user = User.objects.create_user(email="agent@example.com", password=PASSWORD)

        self.assertEqual(user.email, "agent@example.com")
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(str(user), "agent@example.com")

    def test_password_is_hashed_with_djangos_default_hasher(self):
        user = User.objects.create_user(email="agent@example.com", password=PASSWORD)

        self.assertNotEqual(user.password, PASSWORD)
        self.assertEqual(identify_hasher(user.password).algorithm, get_hasher().algorithm)
        self.assertTrue(user.check_password(PASSWORD))

    def test_create_user_without_password_gets_an_unusable_password(self):
        user = User.objects.create_user(email="customer@example.com")
        self.assertFalse(user.has_usable_password())

    def test_create_user_requires_an_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password=PASSWORD)
        with self.assertRaises(ValueError):
            User.objects.create_user(email=None, password=PASSWORD)

    def test_email_is_normalized_to_lowercase(self):
        user = User.objects.create_user(email="  Jane.Doe@Example.COM ", password=PASSWORD)
        self.assertEqual(user.email, "jane.doe@example.com")

    def test_email_must_be_unique_regardless_of_case(self):
        User.objects.create_user(email="jane@example.com", password=PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(email="JANE@example.com", password=PASSWORD)

    def test_create_superuser(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)

        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)

    def test_create_superuser_rejects_missing_flags(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com", password=PASSWORD, is_staff=False
            )
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com", password=PASSWORD, is_superuser=False
            )


class EmailAuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="agent@example.com", password=PASSWORD)

    def test_authenticate_with_email_in_any_letter_case(self):
        self.assertEqual(authenticate(username="agent@example.com", password=PASSWORD), self.user)
        self.assertEqual(authenticate(username="Agent@Example.com", password=PASSWORD), self.user)

    def test_wrong_password_is_rejected(self):
        self.assertIsNone(authenticate(username="agent@example.com", password="wrong"))


class UserAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        self.client.force_login(self.admin)

    def test_user_admin_pages_load(self):
        for url in (
            "/admin/accounts/user/",
            "/admin/accounts/user/add/",
            f"/admin/accounts/user/{self.admin.pk}/change/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_can_create_a_user_by_email(self):
        response = self.client.post(
            "/admin/accounts/user/add/",
            {
                "email": "New.Agent@Example.com",
                "usable_password": "true",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="new.agent@example.com")
        self.assertTrue(user.check_password(PASSWORD))
