"""Rate limits on the authentication endpoints (REST_FRAMEWORK throttle settings)."""

import time
from unittest import mock

from django.contrib.auth import get_user_model
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken

from .helpers import (
    LOGIN_URL,
    LOGOUT_URL,
    ME_URL,
    PASSWORD,
    PASSWORD_RESET_CONFIRM_URL,
    PASSWORD_RESET_URL,
    REFRESH_URL,
    AuthAPITestCase,
)

User = get_user_model()


class AuthThrottlingTests(AuthAPITestCase):
    def assertThrottledAfter(self, limit, send):
        """`send()` is allowed `limit` times, then answered with HTTP 429."""
        for attempt in range(1, limit + 1):
            self.assertNotEqual(send().status_code, 429, f"throttled early, at request {attempt}")
        response = send()
        self.assertEqual(response.status_code, 429)
        return response

    def authenticate_as(self, user):
        self.use_access_token(str(RefreshToken.for_user(user).access_token))

    def wrong_login(self, **extra):
        return self.client.post(
            LOGIN_URL, {"email": "test@deskflow.com", "password": "wrong"}, format="json", **extra
        )

    def test_login_is_limited_per_ip_address(self):
        response = self.assertThrottledAfter(5, self.wrong_login)

        self.assertRegex(
            response.json()["detail"], r"^Request was throttled\. Expected available in \d+ seconds?\.$"
        )
        self.assertTrue(1 <= int(response["Retry-After"]) <= 60)
        # The correct password doesn't get through either...
        self.assertEqual(self.login().status_code, 429)
        # ...nor does a forged X-Forwarded-For header (no trusted proxies).
        self.assertEqual(self.wrong_login(HTTP_X_FORWARDED_FOR="203.0.113.9").status_code, 429)
        # Another client IP has its own limit.
        self.assertEqual(self.wrong_login(REMOTE_ADDR="198.51.100.7").status_code, 401)

    def test_requests_are_allowed_again_after_the_window(self):
        self.assertThrottledAfter(5, self.wrong_login)

        one_minute_later = time.time() + 61
        with mock.patch.object(ScopedRateThrottle, "timer", return_value=one_minute_later):
            self.assertEqual(self.login().status_code, 200)

    def test_token_refresh_is_limited_per_ip_address(self):
        self.assertThrottledAfter(
            30, lambda: self.client.post(REFRESH_URL, {"refresh": "invalid"}, format="json")
        )

    def test_logout_is_limited_per_user(self):
        def logout():
            return self.client.post(LOGOUT_URL, {"refresh": "invalid"}, format="json")

        self.authenticate_as(self.user)
        self.assertThrottledAfter(10, logout)

        # Same IP address, different user: not affected.
        self.authenticate_as(User.objects.create_user(email="other@deskflow.com", password=PASSWORD))
        self.assertEqual(logout().status_code, 400)

    def test_current_user_endpoint_is_limited_per_user(self):
        self.authenticate_as(self.user)

        self.assertThrottledAfter(100, lambda: self.client.get(ME_URL))

        self.authenticate_as(User.objects.create_user(email="other@deskflow.com", password=PASSWORD))
        self.assertEqual(self.client.get(ME_URL).status_code, 200)

    def test_password_reset_request_is_limited_per_ip_address(self):
        self.assertThrottledAfter(
            5,
            lambda: self.client.post(PASSWORD_RESET_URL, {"email": "nobody@deskflow.com"}, format="json"),
        )

    def test_password_reset_confirm_is_limited_per_ip_address(self):
        payload = {"uid": "invalid", "token": "invalid", "new_password": "NewStrongPassword@123"}

        self.assertThrottledAfter(
            10, lambda: self.client.post(PASSWORD_RESET_CONFIRM_URL, payload, format="json")
        )
        # Separate from the reset-request limit, so a few failed confirmations
        # don't stop the user from requesting a new link.
        response = self.client.post(PASSWORD_RESET_URL, {"email": "nobody@deskflow.com"}, format="json")
        self.assertEqual(response.status_code, 200)
