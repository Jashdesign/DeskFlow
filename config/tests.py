import uuid
from unittest import mock
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache, caches
from django.core.cache.backends.redis import RedisCache
from django.db import OperationalError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.automation import tasks as automation_tasks
from apps.notifications import tasks as notification_tasks
from config.celery import app as celery_app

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

    def test_is_not_rate_limited(self):
        # More requests than the largest per-minute API limit (100).
        statuses = {self.client.get(HEALTH_URL).status_code for _ in range(110)}
        self.assertEqual(statuses, {200})


class RedisCacheTests(SimpleTestCase):
    """Uses the real configured cache: Redis must be running (docker compose up -d redis)."""

    def test_default_cache_is_redis_and_reachable(self):
        self.assertIsInstance(caches["default"], RedisCache)

        key = f"deskflow:test:{uuid.uuid4()}"
        cache.set(key, "ok", timeout=30)
        self.addCleanup(cache.delete, key)
        self.assertEqual(cache.get(key), "ok")


class CeleryConfigurationTests(SimpleTestCase):
    def test_broker_and_cache_use_separate_redis_databases(self):
        broker = urlparse(settings.CELERY_BROKER_URL)
        cache_location = urlparse(settings.CACHES["default"]["LOCATION"])

        self.assertEqual(broker.scheme, "redis")
        self.assertNotEqual(broker.path, cache_location.path)

    def test_tasks_carry_json_only_and_store_no_results(self):
        self.assertEqual(celery_app.conf.accept_content, ["json"])
        self.assertEqual(celery_app.conf.task_serializer, "json")
        self.assertTrue(celery_app.conf.task_ignore_result)
        self.assertIsNone(celery_app.conf.result_backend)
        # The test runner keeps tasks in-process, away from the real broker.
        self.assertTrue(celery_app.conf.task_always_eager)

    def test_beat_runs_the_outbox_and_the_automation_every_minute(self):
        schedule = {
            entry["task"]: entry["schedule"] for entry in celery_app.conf.beat_schedule.values()
        }

        self.assertEqual(
            schedule,
            {
                notification_tasks.process_email_outbox.name: 60.0,
                automation_tasks.run_due_automation.name: 60.0,
            },
        )
        for name in schedule:
            self.assertIn(name, celery_app.tasks)


class ApiDocumentationTests(TestCase):
    def get_schema(self):
        response = self.client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_schema_documents_every_endpoint(self):
        paths = self.get_schema()["paths"]

        for path in (
            "/api/v1/auth/login/",
            "/api/v1/auth/refresh/",
            "/api/v1/auth/logout/",
            "/api/v1/auth/password-reset/",
            "/api/v1/auth/password-reset/confirm/",
            "/api/v1/auth/me/",
            "/api/v1/organizations/register/",
            "/api/v1/organizations/verify-email/",
            "/api/v1/organizations/{organization_slug}/membership/",
            "/api/v1/public/{organization_slug}/organization/",
            "/api/v1/organizations/{organization_slug}/members/",
            "/api/v1/organizations/{organization_slug}/members/{membership_id}/",
            "/api/v1/organizations/{organization_slug}/members/{membership_id}/role/",
            "/api/v1/organizations/{organization_slug}/members/{membership_id}/deactivate/",
            "/api/v1/organizations/{organization_slug}/members/{membership_id}/reactivate/",
            "/api/v1/organizations/{organization_slug}/invitations/",
            "/api/v1/organizations/{organization_slug}/invitations/{invitation_id}/resend/",
            "/api/v1/organizations/{organization_slug}/invitations/{invitation_id}/revoke/",
            "/api/v1/invitations/accept/",
            "/api/v1/organizations/{organization_slug}/categories/",
            "/api/v1/organizations/{organization_slug}/categories/{category_id}/",
            "/api/v1/organizations/{organization_slug}/tickets/",
            "/api/v1/organizations/{organization_slug}/tickets/{ticket_number}/",
            "/api/v1/organizations/{organization_slug}/tickets/{ticket_number}/comments/",
            "/api/v1/organizations/{organization_slug}/tickets/{ticket_number}/history/",
            "/api/v1/organizations/{organization_slug}/tickets/{ticket_number}/attachments/{attachment_id}/",
            "/api/v1/public/{organization_slug}/categories/",
            "/api/v1/public/{organization_slug}/ticket-submissions/",
            "/api/v1/public/{organization_slug}/ticket-submissions/confirm/",
            "/api/v1/public/{organization_slug}/tickets/",
            "/api/v1/public/{organization_slug}/tickets/{ticket_number}/",
            "/api/v1/public/{organization_slug}/tickets/{ticket_number}/close/",
            "/api/v1/public/{organization_slug}/tickets/{ticket_number}/reopen/",
            "/api/v1/public/{organization_slug}/tickets/{ticket_number}/comments/",
            "/api/v1/public/{organization_slug}/tickets/{ticket_number}/attachments/{attachment_id}/",
            "/api/v1/organizations/{organization_slug}/notifications/",
            "/api/v1/organizations/{organization_slug}/notifications/unread-count/",
            "/api/v1/organizations/{organization_slug}/notifications/{notification_id}/read/",
            "/api/v1/organizations/{organization_slug}/notifications/read-all/",
            "/api/v1/organizations/{organization_slug}/notification-preferences/",
            "/api/v1/public/{organization_slug}/notifications/",
            "/api/v1/public/{organization_slug}/notifications/unread-count/",
            "/api/v1/public/{organization_slug}/notifications/{notification_id}/read/",
            "/api/v1/public/{organization_slug}/notifications/read-all/",
            "/api/v1/public/{organization_slug}/notification-preferences/",
            "/api/v1/organizations/{organization_slug}/automation/settings/",
            "/api/v1/organizations/{organization_slug}/automation/assignment-rules/",
            "/api/v1/organizations/{organization_slug}/automation/assignment-rules/{rule_id}/",
            "/api/v1/organizations/{organization_slug}/subscription/",
            "/api/v1/organizations/{organization_slug}/usage/",
            "/api/v1/platform/dashboard/",
            "/api/v1/platform/organizations/",
            "/api/v1/platform/organizations/{organization_id}/",
            "/api/v1/platform/organizations/{organization_id}/members/",
            "/api/v1/platform/organizations/{organization_id}/activate/",
            "/api/v1/platform/organizations/{organization_id}/suspend/",
            "/api/v1/platform/plans/",
            "/api/v1/platform/plans/{plan_id}/",
            "/api/v1/platform/plans/{plan_id}/deactivate/",
            "/api/v1/platform/subscriptions/",
            "/api/v1/platform/subscriptions/{subscription_id}/",
            "/api/v1/platform/subscriptions/{subscription_id}/cancel/",
            "/api/v1/platform/subscriptions/{subscription_id}/renew/",
            "/api/v1/platform/audit-logs/",
            "/api/health/",
        ):
            self.assertIn(path, paths)

    def test_schema_declares_jwt_bearer_authentication(self):
        schema = self.get_schema()

        self.assertEqual(
            schema["components"]["securitySchemes"]["jwtAuth"],
            {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
        )
        paths = schema["paths"]
        self.assertEqual(paths["/api/v1/auth/me/"]["get"]["security"], [{"jwtAuth": []}])
        self.assertEqual(paths["/api/v1/auth/logout/"]["post"]["security"], [{"jwtAuth": []}])
        for path in ("/api/v1/auth/login/", "/api/v1/auth/refresh/",
                     "/api/v1/auth/password-reset/", "/api/v1/auth/password-reset/confirm/",
                     "/api/v1/organizations/register/", "/api/v1/organizations/verify-email/"):
            self.assertNotIn({"jwtAuth": []}, paths[path]["post"].get("security", []))
        # Tenant endpoints need a token; accepting an invitation works with or without one.
        members = paths["/api/v1/organizations/{organization_slug}/members/"]["get"]
        self.assertEqual(members["security"], [{"jwtAuth": []}])
        membership = paths["/api/v1/organizations/{organization_slug}/membership/"]["get"]
        self.assertEqual(membership["security"], [{"jwtAuth": []}])
        self.assertEqual(paths["/api/v1/invitations/accept/"]["post"]["security"], [{"jwtAuth": []}, {}])
        # Customer portal: tickets need a token, the visitor form doesn't, and
        # confirming a visitor's request works with or without one.
        public = "/api/v1/public/{organization_slug}/"
        self.assertEqual(paths[public + "tickets/"]["post"]["security"], [{"jwtAuth": []}])
        self.assertEqual(paths[public + "categories/"]["get"]["security"], [{}])
        self.assertEqual(paths[public + "organization/"]["get"]["security"], [{}])
        self.assertEqual(paths[public + "ticket-submissions/"]["post"]["security"], [{}])
        self.assertEqual(
            paths[public + "ticket-submissions/confirm/"]["post"]["security"], [{"jwtAuth": []}, {}]
        )

    def test_swagger_ui_is_served(self):
        response = self.client.get("/api/docs/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "swagger-ui")
