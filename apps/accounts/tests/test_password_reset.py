import logging
import re
from datetime import datetime, timedelta
from smtplib import SMTPException
from unittest import mock

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core import mail
from django.test import override_settings
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.views import PasswordResetRequestView

from .helpers import (
    NEW_PASSWORD,
    PASSWORD,
    PASSWORD_RESET_CONFIRM_URL,
    PASSWORD_RESET_URL,
    REFRESH_URL,
    AuthAPITestCase,
    User,
)

GENERIC_RESPONSE = {"detail": PasswordResetRequestView.SUCCESS_MESSAGE}
INVALID_LINK = {"non_field_errors": ["The password reset link is invalid or has expired."]}
RESET_LINK = re.compile(r"https://app\.deskflow\.test/reset-password/(?P<uid>[^/\s]+)/(?P<token>[^/\s]+)/")


@override_settings(FRONTEND_URL="https://app.deskflow.test")
class PasswordResetRequestTests(AuthAPITestCase):
    def request_reset(self, email):
        return self.client.post(PASSWORD_RESET_URL, {"email": email}, format="json")

    def test_valid_request_emails_a_reset_link(self):
        response = self.request_reset("test@deskflow.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), GENERIC_RESPONSE)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["test@deskflow.com"])
        self.assertEqual(message.subject, "Reset your DeskFlow password")
        self.assertEqual(message.from_email, settings.DEFAULT_FROM_EMAIL)

        link = RESET_LINK.search(message.body)
        self.assertIsNotNone(link, message.body)
        self.assertEqual(force_str(urlsafe_base64_decode(link["uid"])), str(self.user.pk))
        self.assertTrue(default_token_generator.check_token(self.user, link["token"]))
        self.assertNotIn(link["token"].encode(), response.content)

    def test_unknown_email_gets_the_same_response_and_no_email(self):
        known = self.request_reset("test@deskflow.com")
        mail.outbox.clear()

        unknown = self.request_reset("nobody@deskflow.com")

        self.assertEqual(unknown.status_code, known.status_code)
        self.assertEqual(unknown.json(), known.json())
        self.assertEqual(mail.outbox, [])

    def test_email_lookup_is_case_insensitive(self):
        self.request_reset("TEST@DeskFlow.com")

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["test@deskflow.com"])

    def test_inactive_user_gets_no_email(self):
        self.user.is_active = False
        self.user.save()

        response = self.request_reset("test@deskflow.com")

        self.assertEqual(response.json(), GENERIC_RESPONSE)
        self.assertEqual(mail.outbox, [])

    def test_user_without_a_usable_password_gets_no_email(self):
        User.objects.create_user(email="nopassword@deskflow.com")

        response = self.request_reset("nopassword@deskflow.com")

        self.assertEqual(response.json(), GENERIC_RESPONSE)
        self.assertEqual(mail.outbox, [])

    def test_invalid_email_address_is_rejected(self):
        response = self.request_reset("not-an-email")

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())

    def test_reset_token_is_not_written_to_logs(self):
        with self.assertLogs(level="DEBUG") as logs:
            logging.getLogger(__name__).debug("capture start")
            self.request_reset("test@deskflow.com")

        token = RESET_LINK.search(mail.outbox[0].body)["token"]
        self.assertNotIn(token, "\n".join(logs.output))

    def test_email_failure_keeps_the_generic_response_and_does_not_log_the_token(self):
        with (
            mock.patch(
                "apps.accounts.services.send_password_reset_email",
                side_effect=SMTPException("mail server down"),
            ) as send,
            self.assertLogs("apps.accounts.services", level="ERROR") as logs,
        ):
            response = self.request_reset("test@deskflow.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), GENERIC_RESPONSE)
        token = send.call_args.kwargs["token"]
        self.assertNotIn(token, "\n".join(logs.output))


class PasswordResetConfirmTests(AuthAPITestCase):
    def reset_link_for(self, user):
        # Reload first: the token depends on last_login, which logging in changes.
        user.refresh_from_db()
        return urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)

    def test_logging_in_invalidates_an_earlier_reset_link(self):
        uid, token = self.reset_link_for(self.user)
        self.login()  # updates last_login

        response = self.confirm(uid, token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), INVALID_LINK)
        self.assert_password_unchanged()

    def confirm(self, uid, token, new_password=NEW_PASSWORD):
        return self.client.post(
            PASSWORD_RESET_CONFIRM_URL,
            {"uid": uid, "token": token, "new_password": new_password},
            format="json",
        )

    def assert_password_unchanged(self):
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_valid_confirmation_changes_the_password(self):
        response = self.confirm(*self.reset_link_for(self.user))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"detail": "Your password has been reset. You can now log in."})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertFalse(self.user.check_password(PASSWORD))

    def test_new_password_works_for_login_and_old_one_does_not(self):
        self.confirm(*self.reset_link_for(self.user))

        self.assertEqual(self.login(password=NEW_PASSWORD).status_code, 200)
        self.assertEqual(self.login(password=PASSWORD).status_code, 401)

    def test_invalid_token_is_rejected(self):
        uid, _ = self.reset_link_for(self.user)

        response = self.confirm(uid, "invalid-token")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), INVALID_LINK)
        self.assert_password_unchanged()

    def test_invalid_uid_is_rejected_with_the_same_error(self):
        _, token = self.reset_link_for(self.user)
        unknown_uid = urlsafe_base64_encode(force_bytes(self.user.pk + 999))

        for uid in ("not-base64!", unknown_uid, ""):
            with self.subTest(uid=uid):
                response = self.confirm(uid, token)
                self.assertEqual(response.status_code, 400)
                if uid:  # an empty uid fails field validation instead
                    self.assertEqual(response.json(), INVALID_LINK)
        self.assert_password_unchanged()

    def test_expired_token_is_rejected(self):
        uid, token = self.reset_link_for(self.user)
        after_expiry = datetime.now() + timedelta(seconds=settings.PASSWORD_RESET_TIMEOUT + 60)

        with mock.patch.object(PasswordResetTokenGenerator, "_now", return_value=after_expiry):
            response = self.confirm(uid, token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), INVALID_LINK)
        self.assert_password_unchanged()

    def test_weak_new_password_is_rejected_by_django_validators(self):
        uid, token = self.reset_link_for(self.user)

        response = self.confirm(uid, token, new_password="12345")

        self.assertEqual(response.status_code, 400)
        errors = response.json()["new_password"]
        self.assertIn("This password is too short. It must contain at least 8 characters.", errors)
        self.assertIn("This password is entirely numeric.", errors)
        self.assert_password_unchanged()

    def test_used_token_cannot_be_reused(self):
        uid, token = self.reset_link_for(self.user)
        self.assertEqual(self.confirm(uid, token).status_code, 200)

        response = self.confirm(uid, token, new_password="AnotherStrongPass@456")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), INVALID_LINK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

    def test_reset_revokes_existing_refresh_tokens(self):
        refresh = self.get_tokens()["refresh"]

        self.confirm(*self.reset_link_for(self.user))

        response = self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Token is blacklisted")

    def test_inactive_user_cannot_reset(self):
        uid, token = self.reset_link_for(self.user)
        self.user.is_active = False
        self.user.save()

        response = self.confirm(uid, token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), INVALID_LINK)

    def test_missing_fields_are_rejected(self):
        response = self.client.post(PASSWORD_RESET_CONFIRM_URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"uid", "token", "new_password"})


@override_settings(FRONTEND_URL="https://app.deskflow.test")
class PasswordResetEndToEndTests(AuthAPITestCase):
    def test_link_from_email_resets_password_and_new_password_logs_in(self):
        self.client.post(PASSWORD_RESET_URL, {"email": "test@deskflow.com"}, format="json")
        link = RESET_LINK.search(mail.outbox[0].body)

        response = self.client.post(
            PASSWORD_RESET_CONFIRM_URL,
            {"uid": link["uid"], "token": link["token"], "new_password": NEW_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        tokens = self.get_tokens(password=NEW_PASSWORD)
        self.assertEqual(RefreshToken(tokens["refresh"])["user_id"], str(self.user.pk))
