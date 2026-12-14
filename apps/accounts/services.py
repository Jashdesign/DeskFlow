"""Password reset and refresh-token revocation."""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from .emails import send_password_reset_email

logger = logging.getLogger(__name__)

User = get_user_model()


def request_password_reset(email):
    """
    Email a reset link if ``email`` belongs to an active user with a usable
    password (the same rules as Django's PasswordResetForm).

    Any other email is silently ignored, so callers can't tell whether an
    account exists.
    """
    try:
        user = User.objects.get_by_natural_key(email)
    except User.DoesNotExist:
        return
    if not user.is_active or not user.has_usable_password():
        return

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    try:
        send_password_reset_email(user, uid=uid, token=token)
    except Exception:
        # Log without the token, and swallow the error so the API response stays
        # identical for known and unknown addresses.
        logger.exception("Could not send password reset email to user id=%s.", user.pk)


def get_user_from_uid(uidb64):
    """Decode the ``uid`` from a reset link. Returns the active user or None."""
    try:
        user_pk = force_str(urlsafe_base64_decode(uidb64))
        return User.objects.get(pk=user_pk, is_active=True)
    except (TypeError, ValueError, OverflowError, ValidationError, User.DoesNotExist):
        return None


@transaction.atomic
def reset_password(user, new_password):
    """
    Set the new password and revoke all of the user's refresh tokens.

    The reset token is derived from the password hash, so changing the
    password also makes the used token invalid.
    """
    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_all_refresh_tokens(user)


def revoke_all_refresh_tokens(user):
    """
    Blacklist every unexpired refresh token issued to ``user``.

    Access tokens are not checked against the database, so ones already
    issued stay valid until they expire.
    """
    tokens = OutstandingToken.objects.filter(
        user=user,
        expires_at__gt=timezone.now(),
        blacklistedtoken__isnull=True,
    )
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in tokens],
        ignore_conflicts=True,
    )
