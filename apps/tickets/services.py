"""
Ticket operations: numbering, creation (by customers and from confirmed
visitor requests), staff updates, closing and reopening, comments and
attachments. Views and automation write tickets only through these
functions, so the rules a foreign key can't express (same organisation,
roles, history) live here, and so does the dispatch of every ticket event to
automation (SLA timers, category assignment) and notifications.
"""

import logging
import secrets
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.text import get_valid_filename

from apps.automation import services as automation
from apps.notifications import services as notifications
from apps.organizations.models import Membership, MembershipRole, Organization
from apps.organizations.services import hash_token
from apps.platform_admin import access

from .emails import send_ticket_submission_email
from .models import (
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketEvent,
    TicketHistory,
    TicketStatus,
    TicketSubmission,
)
from .validators import ATTACHMENT_CONTENT_TYPES

logger = logging.getLogger(__name__)

User = get_user_model()

MAX_OPEN_SUBMISSIONS_PER_EMAIL = 3
ORIGINAL_NAME_MAX_LENGTH = 255

STAFF_CANNOT_SUBMIT = "Staff members of this organization can't open tickets as customers."
MEMBERSHIP_DEACTIVATED = "Your access to this organization has been deactivated."
ACCOUNT_EXISTS = (
    "An account already exists for this email address. Log in to confirm your request."
)
TICKET_CLOSED = "This ticket is closed. Please create a new ticket."

HISTORY_EVENTS = {
    "status": TicketEvent.STATUS_CHANGED,
    "priority": TicketEvent.PRIORITY_CHANGED,
    "assigned_to": TicketEvent.ASSIGNEE_CHANGED,
    "category": TicketEvent.CATEGORY_CHANGED,
}


class TicketPermissionError(Exception):
    """The user can't act as a customer of this organisation."""


class TicketStateError(Exception):
    """The ticket's status doesn't allow the requested action."""


class InvalidSubmissionToken(Exception):
    pass


class SubmissionForAnotherAccount(Exception):
    pass


class SubmissionAccountExists(Exception):
    pass


def allocate_ticket_number(organization):
    """
    Return the next ticket number for ``organization`` (1, 2, 3, ...).

    Call it inside transaction.atomic() and create the ticket in the same
    transaction. The organisation row stays locked until that transaction
    ends, so simultaneous requests for one organisation take turns and each
    sees the number the previous one used. Other organisations aren't
    blocked. A rolled-back ticket doesn't use up its number.
    """
    Organization.objects.select_for_update().get(pk=organization.pk)
    highest = Ticket.objects.filter(organization=organization).aggregate(Max("number"))["number__max"]
    return (highest or 0) + 1


def create_customer_ticket(*, organization, user, subject, description, category=None, attachments=()):
    """
    Open a ticket for a logged-in user as a customer of ``organization``,
    creating their customer membership if this is their first ticket.
    """
    with _deleting_stored_files_on_error() as stored_files, transaction.atomic(durable=True):
        ticket = _open_ticket(
            organization=organization,
            user=user,
            subject=subject,
            description=description,
            category=category,
        )
        _store_attachments(ticket, ticket.customer, attachments, stored_files)
    return ticket


def _open_ticket(*, organization, user, subject, description, category):
    """
    Create the ticket and its CREATED history entry, within the plan's
    monthly ticket limit. Only call this inside a transaction.

    The ticket number is allocated first, which locks the organisation row:
    one user's simultaneous first tickets then take turns, and the second
    finds the membership the first one created. Simultaneous tickets also
    count one after the other, so together they can't exceed the limit.
    """
    number = allocate_ticket_number(organization)
    access.ensure_can_create_ticket(organization.pk)
    customer = _customer_membership(organization, user)
    ticket = Ticket.objects.create(
        organization=organization,
        number=number,
        customer=customer,
        category=category,
        subject=subject,
        description=description,
    )
    TicketHistory.objects.create(
        ticket=ticket, actor=customer, event=TicketEvent.CREATED, new_value=ticket.status
    )
    automation_settings = automation.settings_for(organization)
    automation.start_tracking(ticket, automation_settings)
    assignee = automation.auto_assignee(ticket, automation_settings)
    if assignee is not None:
        # Recorded and announced like any assignment, with no actor.
        _apply_changes(ticket, None, {"assigned_to": assignee})
    notifications.ticket_created(ticket)
    return ticket


def _customer_membership(organization, user):
    """
    The user's CUSTOMER membership, created if they have no membership in the
    organisation yet. Staff memberships are refused, and a deactivated
    membership is never reactivated here.
    """
    membership, _ = Membership.objects.get_or_create(
        user=user, organization=organization, defaults={"role": MembershipRole.CUSTOMER}
    )
    if membership.role != MembershipRole.CUSTOMER:
        raise TicketPermissionError(STAFF_CANNOT_SUBMIT)
    if not membership.is_active:
        raise TicketPermissionError(MEMBERSHIP_DEACTIVATED)
    return membership


def update_ticket(ticket, actor, changes):
    """
    Apply a staff member's changes to status, priority, assignee and category.
    Assignees and categories must already be validated for the organisation.
    """
    with transaction.atomic():
        ticket = _lock(ticket)
        _apply_changes(ticket, actor, changes)
    return ticket


def close_ticket(ticket, customer):
    with transaction.atomic():
        ticket = _lock(ticket)
        if ticket.status == TicketStatus.CLOSED:
            raise TicketStateError("This ticket is already closed.")
        _apply_changes(ticket, customer, {"status": TicketStatus.CLOSED})
    return ticket


def reopen_ticket(ticket, customer):
    """Customers can reopen resolved tickets; a closed ticket needs a new one."""
    with transaction.atomic():
        ticket = _lock(ticket)
        if ticket.status == TicketStatus.CLOSED:
            raise TicketStateError(TICKET_CLOSED)
        if ticket.status != TicketStatus.RESOLVED:
            raise TicketStateError("Only resolved tickets can be reopened.")
        _apply_changes(ticket, customer, {"status": TicketStatus.OPEN})
    return ticket


def add_comment(ticket, author, *, body, is_internal=False, attachments=()):
    """
    Add a public reply or (staff only) an internal note. A customer's reply
    puts a ticket that was waiting on them, or resolved, back to OPEN;
    replying to a closed ticket is refused.
    """
    with _deleting_stored_files_on_error() as stored_files, transaction.atomic(durable=True):
        ticket = _lock(ticket)
        if author.role == MembershipRole.CUSTOMER:
            if ticket.status == TicketStatus.CLOSED:
                raise TicketStateError(TICKET_CLOSED)
            if ticket.status in (TicketStatus.WAITING_ON_CUSTOMER, TicketStatus.RESOLVED):
                _apply_changes(ticket, author, {"status": TicketStatus.OPEN})
        comment = TicketComment.objects.create(
            ticket=ticket, author=author, body=body, is_internal=is_internal
        )
        _store_attachments(ticket, author, attachments, stored_files, comment=comment)
        # Every comment counts as activity, which orders the ticket lists.
        ticket.save(update_fields=["updated_at"])
        if author.role != MembershipRole.CUSTOMER and not is_internal:
            automation.record_first_response(ticket)
        notifications.comment_added(ticket, comment)
    return comment


def close_automatically(ticket):
    """Automation's closing of a ticket that stayed resolved; history and notifications have no actor."""
    with transaction.atomic():
        ticket = _lock(ticket)
        _apply_changes(ticket, None, {"status": TicketStatus.CLOSED})
    return ticket


def _lock(ticket):
    # Serialises changes to one ticket, so history records the true old values.
    return Ticket.objects.select_for_update().get(pk=ticket.pk)


def _apply_changes(ticket, actor, changes):
    """
    Save the fields that actually change, record one history entry for each,
    and pass the changes on to automation and notifications. ``actor`` is
    None for changes made by automation.
    """
    changed_fields = []
    history = []
    for field, value in changes.items():
        old_value = getattr(ticket, field)
        if old_value == value:
            continue
        history.append(
            TicketHistory(
                ticket=ticket,
                actor=actor,
                event=HISTORY_EVENTS[field],
                old_value=_snapshot(old_value),
                new_value=_snapshot(value),
            )
        )
        setattr(ticket, field, value)
        changed_fields.append(field)
    if changed_fields:
        ticket.save(update_fields=[*changed_fields, "updated_at"])
        TicketHistory.objects.bulk_create(history)
        if "status" in changed_fields:
            automation.record_status_change(ticket, automatic=actor is None)
        notifications.ticket_changed(ticket, actor, history)


def _snapshot(value):
    """History keeps text, so entries stay readable after the related rows change."""
    if value is None:
        return ""
    if isinstance(value, Membership):
        return value.user.get_full_name() or value.user.email
    return str(value)


@contextmanager
def _deleting_stored_files_on_error():
    """
    Collects the names of files stored inside the block and deletes them if
    the block fails, including when its transaction can't commit: rolling
    back the database doesn't remove files. Use it outside a durable
    transaction.atomic(), so the commit happens inside it.
    """
    stored_files = []
    try:
        yield stored_files
    except BaseException:
        for name in stored_files:
            try:
                default_storage.delete(name)
            except OSError:
                logger.exception("Could not delete orphaned attachment file %s.", name)
        raise


def _store_attachments(ticket, uploaded_by, files, stored_files, comment=None):
    """
    Save validated uploads (see validators.validate_attachment) for the
    ticket, if the plan includes attachments and has room for them.
    """
    if files:
        access.ensure_can_store_attachments(ticket.organization_id, files)
    for uploaded_file in files:
        extension = Path(uploaded_file.name).suffix.lower()
        attachment = TicketAttachment(
            ticket=ticket,
            comment=comment,
            uploaded_by=uploaded_by,
            original_name=_clean_file_name(uploaded_file.name),
            content_type=ATTACHMENT_CONTENT_TYPES[extension],
            size=uploaded_file.size,
        )
        # Store the file first, so its name is known before the row is inserted.
        attachment.file.save(uploaded_file.name, uploaded_file, save=False)
        stored_files.append(attachment.file.name)
        attachment.save()


def _clean_file_name(name):
    """The uploaded name without any path, kept only to name the download."""
    path = Path(name.replace("\\", "/").rsplit("/", 1)[-1])
    try:
        cleaned = get_valid_filename(path.name)
    except SuspiciousFileOperation:
        cleaned = f"attachment{path.suffix.lower()}"
    if len(cleaned) > ORIGINAL_NAME_MAX_LENGTH:
        suffix = Path(cleaned).suffix
        cleaned = cleaned[: ORIGINAL_NAME_MAX_LENGTH - len(suffix)] + suffix
    return cleaned


def submit_ticket_request(*, organization, email, first_name, last_name, subject, description, category=None):
    """
    Store a visitor's ticket request and email them a confirmation link.

    No account, membership or ticket exists until the link is confirmed.
    Each email address can have at most MAX_OPEN_SUBMISSIONS_PER_EMAIL open
    (unconfirmed, unexpired) requests per organisation; further requests are
    dropped without an email, and the caller answers exactly as on success.
    Returns the TicketSubmission, or None if it was dropped.
    """
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    with transaction.atomic():
        # The organisation row lock makes simultaneous requests count one
        # after the other, so together they can't exceed the limit.
        Organization.objects.select_for_update().get(pk=organization.pk)
        # Refused openly rather than dropped: the confirmation would fail too.
        access.ensure_can_create_ticket(organization.pk)
        open_requests = TicketSubmission.objects.filter(
            organization=organization, email=email, confirmed_at__isnull=True, expires_at__gt=now
        )
        if open_requests.count() >= MAX_OPEN_SUBMISSIONS_PER_EMAIL:
            return None
        submission = TicketSubmission.objects.create(
            organization=organization,
            email=email,
            first_name=first_name,
            last_name=last_name,
            category=category,
            subject=subject,
            description=description,
            token_digest=hash_token(token),
            expires_at=now + timedelta(seconds=settings.TICKET_SUBMISSION_TIMEOUT),
        )
        transaction.on_commit(lambda: send_ticket_submission_email(submission, token), robust=True)
    return submission


def get_open_submission(organization, token, *, lock=False):
    """
    Return the organisation's request that ``token`` belongs to, if it can
    still be confirmed. With lock=True the row stays locked until the
    transaction ends.
    """
    submissions = TicketSubmission.objects.select_for_update() if lock else TicketSubmission.objects.all()
    submission = submissions.filter(organization=organization, token_digest=hash_token(token)).first()
    if submission is None:
        raise InvalidSubmissionToken("This confirmation link is invalid.")
    if submission.confirmed_at is not None:
        raise InvalidSubmissionToken("This request has already been confirmed.")
    if submission.expires_at <= timezone.now():
        raise InvalidSubmissionToken("This confirmation link has expired.")
    return submission


def confirm_ticket_request(*, organization, token, user=None, password=None):
    """
    Turn a visitor's request into a ticket once they confirm the emailed link.

    - ``user`` (logged in): must own the request's email address.
    - no user: an account is created for the email address with
      ``password``. The token proves control of the address, because it was
      only ever sent there. If the address already has an account, its owner
      must log in instead; nothing is created or activated.

    Everything happens in one transaction, with the request row locked, so
    a link works only once.
    """
    with transaction.atomic():
        submission = get_open_submission(organization, token, lock=True)
        if user is None:
            user = _create_account(submission, password)
        elif user.email.lower() != submission.email:
            raise SubmissionForAnotherAccount
        category = submission.category
        if category is not None and not category.is_active:
            # Deactivated since the request was made.
            category = None
        ticket = _open_ticket(
            organization=organization,
            user=user,
            subject=submission.subject,
            description=submission.description,
            category=category,
        )
        submission.confirmed_at = timezone.now()
        submission.ticket = ticket
        submission.save(update_fields=["confirmed_at", "ticket"])
    return ticket


def _create_account(submission, password):
    if User.objects.filter(email__iexact=submission.email).exists():
        raise SubmissionAccountExists(ACCOUNT_EXISTS)
    try:
        with transaction.atomic():
            return User.objects.create_user(
                email=submission.email,
                password=password,
                first_name=submission.first_name,
                last_name=submission.last_name,
            )
    except IntegrityError:
        # The address got an account a moment ago, e.g. through a company
        # registration or invitation running at the same time.
        raise SubmissionAccountExists(ACCOUNT_EXISTS) from None
