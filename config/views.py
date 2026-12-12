"""
Project-level views that do not belong to any single app.
"""

import logging

from django.db import connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


def database_is_reachable():
    """
    Run a tiny ``SELECT 1`` query against the default database.

    Returns True on success and False on any failure. The failure details
    (host, port, driver message) are written to the server log only and are
    never sent back to the client.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # a health check must answer, never crash with a 500
        logger.exception("Health check: database is unreachable.")
        return False
    return True


class HealthCheckView(APIView):
    """
    GET /api/health/

    Reports whether Django is running and can reach PostgreSQL. Used by
    Docker's healthcheck, load balancers and humans.

    Public on purpose: authentication, permission and throttling are switched
    off explicitly, so the endpoint keeps working after JWT authentication
    becomes the project-wide default in a later module.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []
    renderer_classes = [JSONRenderer]  # always JSON, never the browsable API

    def get(self, request):
        if database_is_reachable():
            return Response({"status": "healthy", "database": "connected"})

        return Response(
            {"status": "unhealthy", "database": "disconnected"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
