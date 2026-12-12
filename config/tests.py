from unittest import mock

from django.db import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse

HEALTH_URL = "/api/health/"


class HealthCheckTests(TestCase):
    def test_url_name_resolves(self):
        self.assertEqual(reverse("health-check"), HEALTH_URL)

    def test_healthy_when_database_is_reachable(self):
        response = self.client.get(HEALTH_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"status": "healthy", "database": "connected"})

    def test_unhealthy_when_database_is_unreachable(self):
        driver_message = (
            'connection to server at "10.0.0.5", port 5432 failed: '
            'password authentication failed for user "deskflow_user"'
        )
        with (
            mock.patch("config.views.connection") as fake_connection,
            self.assertLogs("config.views", level="ERROR"),
        ):
            fake_connection.cursor.side_effect = OperationalError(driver_message)
            response = self.client.get(HEALTH_URL)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unhealthy", "database": "disconnected"})
        # Nothing from the internal error may leak into the response.
        for secret in (b"10.0.0.5", b"5432", b"deskflow_user", b"password", b"Traceback"):
            self.assertNotIn(secret, response.content)

    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework.authentication.SessionAuthentication",
            ],
            "DEFAULT_PERMISSION_CLASSES": [
                "rest_framework.permissions.IsAuthenticated",
            ],
        }
    )
    def test_stays_public_when_authentication_becomes_the_default(self):
        response = self.client.get(HEALTH_URL)
        self.assertEqual(response.status_code, 200)

    def test_only_safe_methods_are_allowed(self):
        self.assertEqual(self.client.post(HEALTH_URL).status_code, 405)
        self.assertEqual(self.client.head(HEALTH_URL).status_code, 200)
