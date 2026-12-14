"""
Project-level views that do not belong to any single app.
"""

import logging

from django.db import connection
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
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

    @extend_schema(
        tags=["health"],
        summary="Health check",
        description="Public. Reports whether Django is running and PostgreSQL is reachable.",
        responses={
            200: OpenApiResponse(
                response=inline_serializer(
                    "HealthStatus",
                    fields={"status": serializers.CharField(), "database": serializers.CharField()},
                ),
                description="Healthy.",
                examples=[OpenApiExample("Healthy", value={"status": "healthy", "database": "connected"})],
            ),
            503: OpenApiResponse(
                description="Database unreachable.",
                examples=[
                    OpenApiExample("Unhealthy", value={"status": "unhealthy", "database": "disconnected"}),
                ],
            ),
        },
    )
    def get(self, request):
        if database_is_reachable():
            return Response({"status": "healthy", "database": "connected"})

        return Response(
            {"status": "unhealthy", "database": "disconnected"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
