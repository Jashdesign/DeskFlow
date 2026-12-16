from django.db import models

from apps.organizations.models import Membership
from apps.tickets.models import Ticket


class NotificationEvent(models.TextChoices):
    TICKET_CREATED = "TICKET_CREATED", "Ticket created"
    TICKET_ASSIGNED = "TICKET_ASSIGNED", "Ticket assigned"
    TICKET_REASSIGNED = "TICKET_REASSIGNED", "Ticket reassigned"
    CUSTOMER_REPLIED = "CUSTOMER_REPLIED", "Customer replied"
    SUPPORT_REPLIED = "SUPPORT_REPLIED", "Support replied"
    TICKET_STATUS_CHANGED = "TICKET_STATUS_CHANGED", "Ticket status changed"
    TICKET_RESOLVED = "TICKET_RESOLVED", "Ticket resolved"
    TICKET_CLOSED = "TICKET_CLOSED", "Ticket closed"
    TICKET_REOPENED = "TICKET_REOPENED", "Ticket reopened"
    FIRST_RESPONSE_SLA_BREACHED = "FIRST_RESPONSE_SLA_BREACHED", "First-response SLA breached"
    RESOLUTION_SLA_BREACHED = "RESOLUTION_SLA_BREACHED", "Resolution SLA breached"
    CUSTOMER_REMINDER = "CUSTOMER_REMINDER", "Customer reminder"
    TICKET_AUTO_CLOSED = "TICKET_AUTO_CLOSED", "Ticket closed automatically"


class Notification(models.Model):
    """
    One recipient's notice of one ticket event, and the content of its email.

    The recipient is a Membership, so a person with accounts in several
    organisations gets each organisation's notifications separately. Title
    and message never contain comment text; they name the ticket and what
    happened.
    """

    recipient = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="notifications")
    ticket = models.ForeignKey(
        Ticket, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications"
    )
    event_type = models.CharField(max_length=40, choices=NotificationEvent.choices)
    title = models.CharField(max_length=255)
    message = models.TextField()
    in_app = models.BooleanField(
        default=True,
        help_text="False if the recipient turned in-app notifications off; the record then only carries the email.",
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    # Names the business event (e.g. one comment or one history entry), so
    # repeating the same event can never notify the same recipient twice.
    idempotency_key = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "idempotency_key"],
                name="unique_notification_per_recipient_and_event",
            ),
            models.CheckConstraint(
                condition=models.Q(event_type__in=NotificationEvent.values),
                name="notification_event_type_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["recipient", "-created_at"], name="notification_recipient_idx"),
        ]

    def __str__(self):
        return f"{self.title} ({self.recipient})"

    @property
    def organization_id(self):
        # Used by the tenant permissions' object check (IsOrganizationMember).
        return self.recipient.organization_id


class NotificationPreference(models.Model):
    """
    A membership's choice of channels. A membership without a row gets the
    defaults: both channels on.
    """

    membership = models.OneToOneField(
        Membership, on_delete=models.CASCADE, related_name="notification_preference"
    )
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Notification preferences of {self.membership}"


class EmailDeliveryStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SENDING = "SENDING", "Sending"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"


class EmailDelivery(models.Model):
    """
    The outbox entry for a notification's email; the source of truth for
    whether it still has to be sent.

    PENDING is due at next_attempt_at. A worker claims it by moving it to
    SENDING with next_attempt_at a few minutes ahead (a lease): if the worker
    dies mid-send, the lease runs out and the email is tried again.
    """

    notification = models.OneToOneField(
        Notification, on_delete=models.CASCADE, related_name="email_delivery"
    )
    status = models.CharField(
        max_length=20, choices=EmailDeliveryStatus.choices, default=EmailDeliveryStatus.PENDING
    )
    attempt_count = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "email deliveries"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=EmailDeliveryStatus.values),
                name="email_delivery_status_valid",
            ),
        ]
        indexes = [
            # The outbox task's query: pending emails, and expired leases.
            models.Index(
                fields=["next_attempt_at"],
                condition=models.Q(status__in=[EmailDeliveryStatus.PENDING, EmailDeliveryStatus.SENDING]),
                name="email_delivery_due_idx",
            ),
        ]

    def __str__(self):
        return f"Email for notification {self.notification_id} ({self.get_status_display()})"
