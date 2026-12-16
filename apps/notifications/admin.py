from django.contrib import admin, messages

from . import services
from .models import EmailDelivery


@admin.register(EmailDelivery)
class EmailDeliveryAdmin(admin.ModelAdmin):
    """The email outbox, for inspecting failures and sending failed emails again."""

    list_display = ("notification", "status", "attempt_count", "next_attempt_at", "sent_at", "updated_at")
    list_filter = ("status",)
    list_select_related = ("notification__recipient__user", "notification__recipient__organization")
    readonly_fields = [field.name for field in EmailDelivery._meta.fields]
    actions = ["retry"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Send selected failed emails again")
    def retry(self, request, queryset):
        count = services.retry_failed_deliveries(queryset)
        self.message_user(request, f"{count} failed email(s) queued again.", messages.SUCCESS)
