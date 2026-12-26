"""
Company registration, Company Admin email verification, employee management
and employee invitations.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.platform_admin import access
from apps.platform_admin.services import create_default_subscription

from .emails import send_invitation_email, send_verification_email
from .models import Invitation, InvitationStatus, Membership, MembershipRole, Organization

User = get_user_model()

SLUG_RETRY_ATTEMPTS = 3
EMAIL_VERIFICATION_SALT = "organizations.email-verification"

LAST_ACTIVE_ADMIN = "An organization must keep at least one active Company Admin."
EMAIL_ALREADY_MEMBER = "This email address already belongs to a member of this organization."
PENDING_INVITATION_EXISTS = "A pending invitation already exists for this email address."
ALREADY_MEMBER = "You are already a member of this organization."
ACCOUNT_EXISTS = (
    "An account already exists for this email address. Log in to accept the invitation."
)
INVITATION_INVALID = "This invitation link is invalid."


class EmailAlreadyRegistered(Exception):
    pass


class InvalidVerificationToken(Exception):
    pass


class LastActiveAdminError(Exception):
    pass


class InvitationError(Exception):
    """The invitation can't be created, resent, revoked or accepted as asked."""


class InvalidInvitationToken(Exception):
    pass


class InvitationForAnotherAccount(Exception):
    pass


def register_company(
    *,
    company_name,
    company_email,
    admin_first_name,
    admin_last_name,
    admin_email,
    password,
    contact_number="",
    website="",
):
    """
    Create the organisation, its inactive Company Admin, their ADMIN
    membership and the default plan's subscription together, then email a
    verification link once committed.

    Returns the Membership. The slug check in Organization.save() can race
    with a concurrent registration; the unique constraint then rejects the
    insert and the whole transaction is retried with a freshly generated slug.
    """
    for attempt in range(1, SLUG_RETRY_ATTEMPTS + 1):
        organization = Organization(
            name=company_name,
            email=company_email,
            contact_number=contact_number,
            website=website,
        )
        try:
            with transaction.atomic():
                organization.save()
                admin = User.objects.create_user(
                    email=admin_email,
                    password=password,
                    first_name=admin_first_name,
                    last_name=admin_last_name,
                    is_active=False,
                )
                membership = Membership.objects.create(
                    user=admin, organization=organization, role=MembershipRole.ADMIN
                )
                create_default_subscription(organization)
                token = make_email_verification_token(admin)
                # Discarded if the transaction rolls back; robust=True logs a
                # delivery failure instead of failing the committed registration.
                transaction.on_commit(
                    lambda: send_verification_email(membership, token), robust=True
                )
            return membership
        except IntegrityError:
            if User.objects.filter(email__iexact=admin_email).exists():
                raise EmailAlreadyRegistered from None
            slug_taken = Organization.objects.filter(slug=organization.slug).exists()
            if not slug_taken or attempt == SLUG_RETRY_ATTEMPTS:
                raise


def make_email_verification_token(user):
    """Signed, timestamped token; the payload is readable but tamper-proof."""
    return signing.dumps({"user_id": user.pk, "email": user.email}, salt=EMAIL_VERIFICATION_SALT)


def verify_email(token):
    """
    Activate the user a verification token was issued to.

    Only inactive users who have never logged in qualify. That makes tokens
    single-use and stops an old token from reactivating a user who was
    deactivated after they started using their account.
    """
    try:
        payload = signing.loads(
            token, salt=EMAIL_VERIFICATION_SALT, max_age=settings.EMAIL_VERIFICATION_TIMEOUT
        )
    except signing.SignatureExpired:
        raise InvalidVerificationToken("This verification link has expired.") from None
    except signing.BadSignature:
        raise InvalidVerificationToken("This verification link is invalid.") from None

    user = User.objects.filter(pk=payload.get("user_id"), email=payload.get("email")).first()
    if user is None:
        raise InvalidVerificationToken("This verification link is invalid.")
    if user.is_active or user.last_login is not None:
        raise InvalidVerificationToken("This email address has already been verified.")

    user.is_active = True
    user.save(update_fields=["is_active"])


def change_membership_role(membership, role):
    with transaction.atomic():
        membership = _lock_for_admin_change(membership)
        if role != MembershipRole.ADMIN:
            _ensure_not_last_active_admin(membership)
        membership.role = role
        membership.save(update_fields=["role", "updated_at"])
    return membership


def deactivate_membership(membership):
    """
    Remove someone's access to one organisation. Their User account and their
    memberships in other organisations are not touched.
    """
    with transaction.atomic():
        membership = _lock_for_admin_change(membership)
        _ensure_not_last_active_admin(membership)
        membership.is_active = False
        membership.save(update_fields=["is_active", "updated_at"])
    return membership


def reactivate_membership(membership):
    """
    Restore a deactivated employee's access, within the plan's staff limit.
    Pending invitations count, so an invitation already sent can still be accepted.
    """
    with transaction.atomic():
        membership = _lock_for_admin_change(membership)
        if not membership.is_active:
            access.ensure_can_invite_staff(membership.organization_id)
            membership.is_active = True
            membership.save(update_fields=["is_active", "updated_at"])
    return membership


def _lock_for_admin_change(membership):
    """
    Lock the membership's organisation row, then reload the membership.

    Role and status changes are serialised per organisation, so two admins
    demoting or deactivating each other at the same moment can't both pass
    the last-admin check.
    """
    Organization.objects.select_for_update().get(pk=membership.organization_id)
    return Membership.objects.select_related("user").get(pk=membership.pk)


def _ensure_not_last_active_admin(membership):
    is_active_admin = (
        membership.role == MembershipRole.ADMIN
        and membership.is_active
        and membership.user.is_active
    )
    if not is_active_admin:
        return
    other_active_admins = Membership.objects.filter(
        organization_id=membership.organization_id,
        role=MembershipRole.ADMIN,
        is_active=True,
        user__is_active=True,
    ).exclude(pk=membership.pk)
    if not other_active_admins.exists():
        raise LastActiveAdminError(LAST_ACTIVE_ADMIN)


def hash_token(token):
    # The token has 256 bits of randomness, so a fast hash is enough: a leaked
    # digest can't be turned back into a working link.
    return hashlib.sha256(token.encode()).hexdigest()


def invite_employee(*, organization, email, role, invited_by):
    """
    Create a pending invitation and email its link once committed.

    The email may already belong to an account, for example an employee of
    another organisation. The membership is only created when the
    invitation is accepted.
    """
    token = secrets.token_urlsafe(32)
    try:
        with transaction.atomic():
            _ensure_can_invite(organization, email)
            access.ensure_can_invite_staff(organization.pk)
            invitation = Invitation.objects.create(
                organization=organization,
                email=email,
                role=role,
                invited_by=invited_by,
                token_digest=hash_token(token),
                expires_at=timezone.now() + timedelta(seconds=settings.INVITATION_TIMEOUT),
            )
            transaction.on_commit(lambda: send_invitation_email(invitation, token), robust=True)
    except IntegrityError:
        # A concurrent request created a pending invitation for the same email.
        raise InvitationError(PENDING_INVITATION_EXISTS) from None
    return invitation


def resend_invitation(invitation):
    """
    Email a new link for a pending or expired invitation. The old token stops
    working and the expiry time starts again.
    """
    token = secrets.token_urlsafe(32)
    try:
        with transaction.atomic():
            invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
            _ensure_not_closed(invitation)
            _ensure_can_invite(invitation.organization, invitation.email, excluding=invitation)
            access.ensure_can_invite_staff(invitation.organization_id, excluding=invitation)
            invitation.status = InvitationStatus.PENDING
            invitation.token_digest = hash_token(token)
            invitation.expires_at = timezone.now() + timedelta(seconds=settings.INVITATION_TIMEOUT)
            invitation.save(update_fields=["status", "token_digest", "expires_at", "updated_at"])
            transaction.on_commit(lambda: send_invitation_email(invitation, token), robust=True)
    except IntegrityError:
        raise InvitationError(PENDING_INVITATION_EXISTS) from None
    return invitation


def revoke_invitation(invitation):
    with transaction.atomic():
        invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
        _ensure_not_closed(invitation)
        invitation.status = InvitationStatus.REVOKED
        invitation.revoked_at = timezone.now()
        invitation.save(update_fields=["status", "revoked_at", "updated_at"])
    return invitation


def _ensure_can_invite(organization, email, excluding=None):
    if Membership.objects.filter(organization=organization, user__email__iexact=email).exists():
        raise InvitationError(EMAIL_ALREADY_MEMBER)

    other_invitations = Invitation.objects.filter(organization=organization, email=email)
    if excluding is not None:
        other_invitations = other_invitations.exclude(pk=excluding.pk)
    other_invitations.expire_overdue()
    if other_invitations.filter(status=InvitationStatus.PENDING).exists():
        raise InvitationError(PENDING_INVITATION_EXISTS)


def _ensure_not_closed(invitation):
    if invitation.status == InvitationStatus.ACCEPTED:
        raise InvitationError("This invitation has already been accepted.")
    if invitation.status == InvitationStatus.REVOKED:
        raise InvitationError("This invitation has been revoked.")


def get_open_invitation(token, *, lock=False):
    """
    Return the invitation ``token`` belongs to, if it can still be accepted.
    With lock=True the row stays locked until the transaction ends.
    """
    invitations = Invitation.objects.select_for_update() if lock else Invitation.objects.all()
    invitation = invitations.filter(token_digest=hash_token(token)).first()
    if invitation is None or not invitation.organization.is_active:
        raise InvalidInvitationToken(INVITATION_INVALID)
    if invitation.status == InvitationStatus.ACCEPTED:
        raise InvalidInvitationToken("This invitation has already been used.")
    if invitation.status == InvitationStatus.REVOKED:
        raise InvalidInvitationToken("This invitation has been revoked.")
    if invitation.is_expired:
        raise InvalidInvitationToken("This invitation has expired.")
    return invitation


def accept_invitation(token, user):
    """Add an existing, logged-in user to the invitation's organisation."""
    try:
        with transaction.atomic():
            # The row lock makes concurrent acceptances of one token run one
            # after the other; the second then sees ACCEPTED and fails.
            invitation = get_open_invitation(token, lock=True)
            if user.email.lower() != invitation.email:
                raise InvitationForAnotherAccount
            if Membership.objects.filter(user=user, organization=invitation.organization).exists():
                raise InvitationError(ALREADY_MEMBER)
            return _accept(invitation, user)
    except IntegrityError:
        # A concurrent request added the membership first.
        raise InvitationError(ALREADY_MEMBER) from None


def accept_invitation_with_new_account(token, *, first_name, last_name, password):
    """
    Create an active account for the invited email and add it to the
    organisation. The token proves control of the email address, because it
    was only ever sent there.
    """
    try:
        with transaction.atomic():
            invitation = get_open_invitation(token, lock=True)
            if User.objects.filter(email__iexact=invitation.email).exists():
                raise InvitationError(ACCOUNT_EXISTS)
            user = User.objects.create_user(
                email=invitation.email,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            return _accept(invitation, user)
    except IntegrityError:
        # A concurrent request registered the email first.
        raise InvitationError(ACCOUNT_EXISTS) from None


def _accept(invitation, user):
    # Pending invitations were counted when they were sent, but the plan or
    # its limit may have changed since.
    access.ensure_can_add_staff(invitation.organization_id)
    membership = Membership.objects.create(
        user=user, organization=invitation.organization, role=invitation.role
    )
    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["status", "accepted_at", "updated_at"])
    return membership
