import time
from datetime import timedelta
from unittest import mock, skipUnless

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.organizations.tests.test_postgresql_concurrency import HOLD_SECONDS, run_concurrently

from .. import services
from .helpers import (
    LOCAL_MEMORY_CACHE,
    LOGIN_URL,
    LOGOUT_URL,
    ME_URL,
    PASSWORD,
    PASSWORD_RESET_CONFIRM_URL,
    PASSWORD_RESET_URL,
    REFRESH_URL,
    AuthAPITestCase,
    User,
)

INVALID_CREDENTIALS = {"detail": "No active account found with the given credentials"}


def expired(token):
    """Return ``token`` re-signed with an expiry time in the past."""
    token.set_exp(lifetime=-timedelta(seconds=1))
    return str(token)


class AuthUrlTests(SimpleTestCase):
    def test_url_names_resolve_to_the_documented_paths(self):
        for name, path in (
            ("token-login", LOGIN_URL),
            ("token-refresh", REFRESH_URL),
            ("token-logout", LOGOUT_URL),
            ("password-reset", PASSWORD_RESET_URL),
            ("password-reset-confirm", PASSWORD_RESET_CONFIRM_URL),
            ("current-user", ME_URL),
        ):
            with self.subTest(name=name):
                self.assertEqual(reverse(name), path)


class LoginTests(AuthAPITestCase):
    def test_valid_credentials_return_an_access_and_refresh_token(self):
        response = self.login()

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {"access", "refresh"})
        self.assertEqual(AccessToken(data["access"])["user_id"], str(self.user.pk))
        self.assertEqual(RefreshToken(data["refresh"])["user_id"], str(self.user.pk))

    def test_login_updates_last_login(self):
        self.assertIsNone(self.user.last_login)
        self.login()
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

    def test_invalid_password_is_rejected(self):
        response = self.login(password="WrongPassword@123")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), INVALID_CREDENTIALS)

    def test_unknown_email_gets_the_same_response_as_a_wrong_password(self):
        response = self.login(email="nobody@deskflow.com")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), INVALID_CREDENTIALS)

    def test_inactive_user_is_rejected(self):
        self.user.is_active = False
        self.user.save()

        response = self.login()

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), INVALID_CREDENTIALS)

    def test_email_is_matched_case_insensitively(self):
        for email in ("TEST@DESKFLOW.COM", "Test@DeskFlow.com", "  test@deskflow.com  "):
            with self.subTest(email=email):
                response = self.login(email=email)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(RefreshToken(response.json()["refresh"])["user_id"], str(self.user.pk))

    def test_missing_fields_are_rejected(self):
        response = self.client.post(LOGIN_URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"email", "password"})


class TokenRefreshTests(AuthAPITestCase):
    def refresh(self, token):
        return self.client.post(REFRESH_URL, {"refresh": token}, format="json")

    def test_valid_refresh_token_returns_new_access_and_rotated_refresh_token(self):
        tokens = self.get_tokens()

        response = self.refresh(tokens["refresh"])

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {"access", "refresh"})
        self.assertNotEqual(data["refresh"], tokens["refresh"])
        self.use_access_token(data["access"])
        self.assertEqual(self.client.get(ME_URL).status_code, 200)

    def test_old_refresh_token_is_rejected_once_its_replacement_is_used(self):
        old_refresh = self.get_tokens()["refresh"]
        replacement = self.refresh(old_refresh).json()["refresh"]
        self.assertEqual(self.refresh(replacement).status_code, 200)

        response = self.refresh(old_refresh)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Token is blacklisted", "code": "token_not_valid"})
        self.assertTrue(
            BlacklistedToken.objects.filter(token__jti=RefreshToken(old_refresh, verify=False)["jti"]).exists()
        )

    def test_old_refresh_token_gets_the_same_replacement_while_it_is_unused(self):
        # Sent again by a page reloaded mid-refresh, or by a duplicated tab refreshing at the same moment.
        old_refresh = self.get_tokens()["refresh"]
        replacement = self.refresh(old_refresh).json()["refresh"]

        responses = [self.refresh(old_refresh), self.refresh(old_refresh)]

        for response in responses:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["refresh"], replacement)
            self.use_access_token(response.json()["access"])
            self.assertEqual(self.client.get(ME_URL).status_code, 200)
        self.assertEqual(self.refresh(replacement).status_code, 200)

    def test_old_refresh_token_is_rejected_after_the_grace_period(self):
        old_refresh = self.get_tokens()["refresh"]
        self.assertEqual(self.refresh(old_refresh).status_code, 200)

        later = time.time() + settings.REFRESH_TOKEN_REUSE_SECONDS + 1
        with mock.patch("time.time", return_value=later):
            response = self.refresh(old_refresh)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Token is blacklisted")

    def test_grace_period_does_not_apply_to_an_inactive_user(self):
        old_refresh = self.get_tokens()["refresh"]
        self.assertEqual(self.refresh(old_refresh).status_code, 200)
        self.user.is_active = False
        self.user.save()

        response = self.refresh(old_refresh)

        self.assertEqual(response.status_code, 401)

    def test_rotated_refresh_token_works(self):
        first = self.refresh(self.get_tokens()["refresh"]).json()

        second = self.refresh(first["refresh"])

        self.assertEqual(second.status_code, 200)
        self.assertEqual(set(second.json()), {"access", "refresh"})

    def test_expired_refresh_token_is_rejected(self):
        response = self.refresh(expired(RefreshToken.for_user(self.user)))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Token is expired", "code": "token_not_valid"})

    def test_blacklisted_refresh_token_is_rejected(self):
        refresh = self.get_tokens()["refresh"]
        RefreshToken(refresh).blacklist()

        response = self.refresh(refresh)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Token is blacklisted")

    def test_malformed_token_is_rejected(self):
        response = self.refresh("not-a-jwt")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "token_not_valid")

    def test_access_token_cannot_be_used_as_a_refresh_token(self):
        response = self.refresh(self.get_tokens()["access"])

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Token has wrong type")

    def test_inactive_user_cannot_refresh(self):
        refresh = self.get_tokens()["refresh"]
        self.user.is_active = False
        self.user.save()

        response = self.refresh(refresh)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "No active account found for the given token."})

    def test_deleted_user_gets_401_not_500(self):
        refresh = self.get_tokens()["refresh"]
        self.user.delete()

        response = self.refresh(refresh)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "No active account found for the given token."})


@skipUnless(connection.vendor == "postgresql", "Needs PostgreSQL row locks and real transactions.")
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES=LOCAL_MEMORY_CACHE,
)
class SimultaneousRefreshTests(TransactionTestCase):
    def test_two_requests_with_the_same_token_get_the_same_replacement(self):
        # Two tabs of one session refreshing at the same moment.
        cache.clear()
        refresh = str(RefreshToken.for_user(User.objects.create_user(email="tabs@deskflow.com", password=PASSWORD)))
        record_rotation = services.remember_rotation

        def slow_record_rotation(*args):
            # Widens the gap between blacklisting the old token and recording its replacement.
            time.sleep(HOLD_SECONDS)
            record_rotation(*args)

        def send_refresh():
            return APIClient().post(REFRESH_URL, {"refresh": refresh}, format="json")

        with mock.patch.object(services, "remember_rotation", slow_record_rotation):
            outcomes = run_concurrently(send_refresh, send_refresh)

        responses = [response for response, _ in outcomes]
        self.assertEqual([response.status_code for response in responses], [200, 200])
        self.assertEqual(responses[0].json()["refresh"], responses[1].json()["refresh"])


class LogoutTests(AuthAPITestCase):
    def setUp(self):
        super().setUp()
        self.tokens = self.get_tokens()

    def logout(self, refresh):
        return self.client.post(LOGOUT_URL, {"refresh": refresh}, format="json")

    def refresh_works(self, refresh):
        return self.client.post(REFRESH_URL, {"refresh": refresh}, format="json").status_code == 200

    def test_successful_logout_blacklists_the_refresh_token(self):
        self.use_access_token(self.tokens["access"])

        response = self.logout(self.tokens["refresh"])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"detail": "Successfully logged out."})
        jti = RefreshToken(self.tokens["refresh"], verify=False)["jti"]
        self.assertTrue(BlacklistedToken.objects.filter(token__jti=jti).exists())
        self.client.credentials()
        self.assertFalse(self.refresh_works(self.tokens["refresh"]))

    def test_logout_right_after_a_refresh_also_ends_the_previous_token(self):
        new = self.client.post(REFRESH_URL, {"refresh": self.tokens["refresh"]}, format="json").json()
        self.use_access_token(new["access"])

        self.assertEqual(self.logout(new["refresh"]).status_code, 200)

        self.client.credentials()
        self.assertFalse(self.refresh_works(self.tokens["refresh"]))

    def test_logout_requires_an_access_token(self):
        response = self.logout(self.tokens["refresh"])

        self.assertEqual(response.status_code, 401)
        self.assertFalse(BlacklistedToken.objects.exists())

    def test_invalid_refresh_token_is_rejected(self):
        self.use_access_token(self.tokens["access"])

        response = self.logout("not-a-jwt")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"refresh": ["Token is invalid"]})

    def test_already_blacklisted_refresh_token_is_rejected(self):
        self.use_access_token(self.tokens["access"])
        self.assertEqual(self.logout(self.tokens["refresh"]).status_code, 200)

        response = self.logout(self.tokens["refresh"])

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"refresh": ["Token is blacklisted"]})

    def test_expired_refresh_token_is_rejected(self):
        self.use_access_token(self.tokens["access"])

        response = self.logout(expired(RefreshToken.for_user(self.user)))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"refresh": ["Token is expired"]})

    def test_access_token_is_not_accepted_as_the_refresh_token(self):
        self.use_access_token(self.tokens["access"])

        response = self.logout(self.tokens["access"])

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"refresh": ["Token has wrong type"]})

    def test_missing_refresh_token_is_rejected(self):
        self.use_access_token(self.tokens["access"])

        response = self.client.post(LOGOUT_URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("refresh", response.json())

    def test_cannot_blacklist_another_users_refresh_token(self):
        User.objects.create_user(email="other@deskflow.com", password=PASSWORD)
        other_tokens = self.get_tokens(email="other@deskflow.com")
        self.use_access_token(self.tokens["access"])

        response = self.logout(other_tokens["refresh"])

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "This refresh token does not belong to you."})
        self.assertFalse(BlacklistedToken.objects.exists())
        self.client.credentials()
        self.assertTrue(self.refresh_works(other_tokens["refresh"]))

    def test_access_token_stays_valid_until_it_expires(self):
        """Documented behaviour: logout revokes the refresh token only."""
        self.use_access_token(self.tokens["access"])
        self.assertEqual(self.logout(self.tokens["refresh"]).status_code, 200)

        self.assertEqual(self.client.get(ME_URL).status_code, 200)
