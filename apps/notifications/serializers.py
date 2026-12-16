from rest_framework import serializers

from .models import Notification, NotificationPreference


class NotificationSerializer(serializers.ModelSerializer):
    ticket_number = serializers.IntegerField(
        source="ticket.number", read_only=True, allow_null=True, help_text="The ticket the notification is about."
    )

    class Meta:
        model = Notification
        fields = ("id", "event_type", "title", "message", "ticket_number", "is_read", "read_at", "created_at")
        read_only_fields = fields


class UnreadCountSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField(read_only=True)


class ReadAllSerializer(serializers.Serializer):
    updated = serializers.IntegerField(read_only=True, help_text="How many notifications were marked as read.")


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ("in_app_enabled", "email_enabled")
