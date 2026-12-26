import uuid
from pathlib import Path

from django.db import models
from django.db.models.functions import Lower

from apps.organizations.models import Membership, Organization

# Deletion rules, shared by the models below:
# - Deleting an organisation removes all of its ticket data.
# - RESTRICT (not PROTECT) on customer, author, uploader and category blocks
#   deleting those rows on their own, so tickets and conversations can't
#   silently disappear (deactivate instead), but still lets an organisation
#   deletion cascade through them.
# Rules a foreign key can't express (a ticket's customer, assignee, category
# and comment authors belong to the ticket's organisation; assignees are
# ADMIN/AGENT) are enforced by the ticket services, the only write path.


class Category(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="ticket_categories",
    )
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "organization",
                name="unique_category_name_per_organization",
            ),
        ]

    def __str__(self):
        return self.name


class TicketStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    WAITING_ON_CUSTOMER = "WAITING_ON_CUSTOMER", "Waiting on customer"
    RESOLVED = "RESOLVED", "Resolved"
    CLOSED = "CLOSED", "Closed"


class TicketPriority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    URGENT = "URGENT", "Urgent"


class Ticket(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="tickets",
    )
    # Sequential within the organisation (1, 2, 3, ...); allocated by
    # services.allocate_ticket_number().
    number = models.PositiveIntegerField(editable=False)
    customer = models.ForeignKey(
        Membership,
        on_delete=models.RESTRICT,
        related_name="customer_tickets",
    )
    assigned_to = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tickets",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="tickets",
    )
    subject = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=30, choices=TicketStatus.choices, default=TicketStatus.OPEN)
    priority = models.CharField(
        max_length=20, choices=TicketPriority.choices, default=TicketPriority.MEDIUM
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "number"],
                name="unique_ticket_number_per_organization",
            ),
            models.CheckConstraint(condition=models.Q(number__gte=1), name="ticket_number_positive"),
            models.CheckConstraint(
                condition=models.Q(status__in=TicketStatus.values),
                name="ticket_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__in=TicketPriority.values),
                name="ticket_priority_valid",
            ),
        ]
        indexes = [
            # The staff ticket queue filters by organisation and status.
            models.Index(fields=["organization", "status"], name="ticket_org_status_idx"),
            # Plan limits count an organisation's tickets created this month.
            models.Index(fields=["organization", "created_at"], name="ticket_org_created_idx"),
        ]

    def __str__(self):
        return f"#{self.number} {self.subject}"


class TicketComment(models.Model):
    """A public reply, or an internal note that customers must never see."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        Membership,
        on_delete=models.RESTRICT,
        related_name="ticket_comments",
    )
    body = models.TextField()
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        kind = "Internal note" if self.is_internal else "Reply"
        return f"{kind} on ticket #{self.ticket.number}"


def attachment_upload_path(attachment, filename):
    # The stored name is random, so a client-supplied filename never decides
    # where the file is written. The original name is kept for downloads only.
    extension = Path(filename).suffix.lower()
    return f"ticket_attachments/{attachment.ticket.organization_id}/{uuid.uuid4().hex}{extension}"


class TicketAttachment(models.Model):
    """
    A file on a ticket. ``comment`` is empty for files added when the ticket
    was created; otherwise the file is exactly as visible as its comment.
    """

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="attachments")
    comment = models.ForeignKey(
        TicketComment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="attachments",
    )
    uploaded_by = models.ForeignKey(
        Membership,
        on_delete=models.RESTRICT,
        related_name="ticket_attachments",
    )
    file = models.FileField(upload_to=attachment_upload_path, max_length=255)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField(help_text="File size in bytes.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name


class TicketEvent(models.TextChoices):
    CREATED = "CREATED", "Created"
    STATUS_CHANGED = "STATUS_CHANGED", "Status changed"
    PRIORITY_CHANGED = "PRIORITY_CHANGED", "Priority changed"
    ASSIGNEE_CHANGED = "ASSIGNEE_CHANGED", "Assignee changed"
    CATEGORY_CHANGED = "CATEGORY_CHANGED", "Category changed"


class TicketHistory(models.Model):
    """
    Append-only log of a ticket's creation and field changes. Values are
    stored as text snapshots (a status code, an assignee's email, a category
    name), so entries stay readable after the related rows change.
    """

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="history")
    actor = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ticket_changes",
    )
    event = models.CharField(max_length=30, choices=TicketEvent.choices)
    old_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "ticket history"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(event__in=TicketEvent.values),
                name="ticket_history_event_valid",
            ),
        ]

    def __str__(self):
        return f"{self.get_event_display()} on ticket #{self.ticket.number}"


class TicketSubmission(models.Model):
    """
    A ticket request from a visitor who isn't logged in.

    Nothing else exists until the emailed link is confirmed: confirming
    creates the account (if needed), the customer membership and the ticket.
    Only a SHA-256 digest of the link's token is stored.
    """

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="ticket_submissions",
    )
    email = models.EmailField()
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submissions",
    )
    subject = models.CharField(max_length=200)
    description = models.TextField()
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    ticket = models.OneToOneField(
        Ticket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submission",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            # The limit on open requests per email address looks these up.
            models.Index(fields=["organization", "email"], name="ticket_submission_email_idx"),
        ]

    def __str__(self):
        return f"{self.email} - {self.subject}"
