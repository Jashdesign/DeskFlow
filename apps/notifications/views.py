from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework.decorators import action
from rest_framework.generics import GenericAPIView
from rest_framework.mixins import ListModelMixin
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.serializers import DetailSerializer
from apps.organizations.mixins import OrganizationContextMixin
from apps.organizations.permissions import IsOrganizationCustomer, IsOrganizationStaff
from apps.organizations.views import NOT_FOUND_404, STAFF_ERRORS, STAFF_ONLY
from apps.tickets.views import CUSTOMER_ERRORS, CUSTOMER_TICKETS_TAG

from .models import Notification, NotificationPreference
from .serializers import (
    NotificationPreferenceSerializer,
    NotificationSerializer,
    ReadAllSerializer,
    UnreadCountSerializer,
)

NOTIFICATIONS_TAG = "notifications"

CUSTOMER_ONLY = (
    "\n\n**Access:** JWT access token and an active `CUSTOMER` membership in the "
    "organization named by `organization_slug`."
)
CUSTOMER_PORTAL_ERRORS = {**CUSTOMER_ERRORS, 404: NOT_FOUND_404}

NOTIFICATION_404 = OpenApiResponse(
    response=DetailSerializer,
    description="Unknown or inactive organization, or not one of your notifications.",
    examples=[OpenApiExample("Not found", value={"detail": "No Notification matches the given query."})],
)


def document_notifications(tag, access, errors):
    """The same documentation for the staff and the customer notification endpoints."""
    return extend_schema_view(
        list=extend_schema(
            tags=[tag],
            summary="List my notifications",
            description=(
                "Your in-app notifications in this organization, newest first. Paginated "
                "(20 per page). Each organization membership has its own notifications." + access
            ),
            responses={200: NotificationSerializer, **errors},
        ),
        unread_count=extend_schema(
            tags=[tag],
            summary="Count my unread notifications",
            description="The number of your unread in-app notifications in this organization." + access,
            responses={200: UnreadCountSerializer, **errors},
        ),
        read=extend_schema(
            tags=[tag],
            summary="Mark a notification as read",
            description=(
                "Mark one of your notifications as read. Marking it again changes nothing. "
                "Other people's notifications get 404." + access
            ),
            request=None,
            responses={200: NotificationSerializer, **errors, 404: NOTIFICATION_404},
        ),
        read_all=extend_schema(
            tags=[tag],
            summary="Mark all my notifications as read",
            description="Mark all your unread notifications in this organization as read." + access,
            request=None,
            responses={200: ReadAllSerializer, **errors},
        ),
    )


class NotificationViewSet(OrganizationContextMixin, ListModelMixin, GenericViewSet):
    """
    The current membership's in-app notifications. Every query is limited to
    request.membership, so another person's (or organisation's) notification
    ID simply isn't found.
    """

    serializer_class = NotificationSerializer
    throttle_scope = "user"
    lookup_url_kwarg = "notification_id"
    lookup_value_converter = "int"

    def own_notifications(self):
        return Notification.objects.filter(recipient=self.request.membership, in_app=True)

    def get_queryset(self):
        return self.own_notifications().select_related("ticket", "recipient").order_by("-created_at", "-pk")

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request, *args, **kwargs):
        return Response({"unread_count": self.own_notifications().filter(is_read=False).count()})

    @action(detail=True, methods=["post"])
    def read(self, request, *args, **kwargs):
        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request, *args, **kwargs):
        updated = self.own_notifications().filter(is_read=False).update(is_read=True, read_at=timezone.now())
        return Response({"updated": updated})


@document_notifications(NOTIFICATIONS_TAG, STAFF_ONLY, STAFF_ERRORS)
class StaffNotificationViewSet(NotificationViewSet):
    permission_classes = [IsOrganizationStaff]


@document_notifications(CUSTOMER_TICKETS_TAG, CUSTOMER_ONLY, CUSTOMER_PORTAL_ERRORS)
class CustomerNotificationViewSet(NotificationViewSet):
    permission_classes = [IsOrganizationCustomer]


def document_preferences(tag, access, errors):
    return extend_schema_view(
        get=extend_schema(
            tags=[tag],
            summary="Get my notification preferences",
            description=(
                "Your notification channels in this organization. Both are on until you "
                "change them; each organization membership has its own settings." + access
            ),
            responses={200: NotificationPreferenceSerializer, **errors},
        ),
        patch=extend_schema(
            tags=[tag],
            summary="Update my notification preferences",
            description=(
                "Turn in-app or email notifications on or off. The two channels are "
                "independent, and only your own membership in this organization changes. "
                "Other fields are ignored." + access
            ),
            request=NotificationPreferenceSerializer,
            responses={
                200: NotificationPreferenceSerializer,
                400: OpenApiResponse(
                    description="Invalid value.",
                    examples=[OpenApiExample("Not a boolean", value={"email_enabled": ["Must be a valid boolean."]})],
                ),
                **errors,
            },
        ),
    )


class NotificationPreferenceView(OrganizationContextMixin, GenericAPIView):
    """The current membership's preferences; never another membership's."""

    serializer_class = NotificationPreferenceSerializer
    throttle_scope = "user"

    def get(self, request, *args, **kwargs):
        membership = request.membership
        preference = NotificationPreference.objects.filter(membership=membership).first()
        return Response(self.get_serializer(preference or NotificationPreference(membership=membership)).data)

    def patch(self, request, *args, **kwargs):
        preference, _ = NotificationPreference.objects.get_or_create(membership=request.membership)
        serializer = self.get_serializer(preference, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


@document_preferences(NOTIFICATIONS_TAG, STAFF_ONLY, STAFF_ERRORS)
class StaffNotificationPreferenceView(NotificationPreferenceView):
    permission_classes = [IsOrganizationStaff]


@document_preferences(CUSTOMER_TICKETS_TAG, CUSTOMER_ONLY, CUSTOMER_PORTAL_ERRORS)
class CustomerNotificationPreferenceView(NotificationPreferenceView):
    permission_classes = [IsOrganizationCustomer]
