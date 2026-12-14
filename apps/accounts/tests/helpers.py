"""Shared setup for the authentication API tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

User = get_user_model()

PASSWORD = "TestPassword@123"
NEW_PASSWORD = "NewStrongPassword@123"

LOGIN_URL = "/api/v1/auth/login/"
REFRESH_URL = "/api/v1/auth/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
PASSWORD_RESET_URL = "/api/v1/auth/password-reset/"
PASSWORD_RESET_CONFIRM_URL = "/api/v1/auth/password-reset/confirm/"
ME_URL = "/api/v1/auth/me/"

# API tests count rate limits in local memory instead of the shared Redis
# cache, so they are deterministic and never touch development data.
LOCAL_MEMORY_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


# A fast hasher keeps the suite quick; hashing itself is covered in test_models.
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
)
class AuthAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()  # reset rate-limit counters between tests
        self.user = User.objects.create_user(
            email="test@deskflow.com",
            password=PASSWORD,
            first_name="Test",
            last_name="User",
        )

    def login(self, email="test@deskflow.com", password=PASSWORD):
        return self.client.post(LOGIN_URL, {"email": email, "password": password}, format="json")

    def get_tokens(self, email="test@deskflow.com", password=PASSWORD):
        response = self.login(email, password)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def use_access_token(self, access):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
