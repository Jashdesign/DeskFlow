"""Password reset, refresh-token revocation and the refresh-token reuse grace period."""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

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


ROTATION_CACHE_KEY = "refresh-rotation:{}"


def lock_refresh_token(raw_refresh):
    """
    Lock the outstanding-token row of ``raw_refresh`` until the current
    transaction ends, so two requests with the same token are handled one
    after the other. Otherwise the second one can find the token blacklisted
    before its replacement is recorded, and be refused.
    """
    try:
        jti = token_backend.decode(raw_refresh, verify=True).get(jwt_settings.JTI_CLAIM)
    except TokenBackendError:
        return  # Simple JWT rejects the token with the matching error.
    OutstandingToken.objects.select_for_update().filter(jti=jti).first()


def remember_rotation(old_refresh, new_refresh):
    """
    Record which refresh token replaced ``old_refresh``, so that
    ``refresh_rotated_token`` can accept the old one for a short time.
    """
    old_jti = RefreshToken(old_refresh, verify=False)[jwt_settings.JTI_CLAIM]
    new_jti = RefreshToken(new_refresh, verify=False)[jwt_settings.JTI_CLAIM]
    cache.set(
        ROTATION_CACHE_KEY.format(old_jti), new_jti, timeout=settings.REFRESH_TOKEN_REUSE_SECONDS
    )


def refresh_rotated_token(raw_refresh):
    """
    Exchange a refresh token that was rotated moments ago, as long as the token
    that replaced it has not been used. Returns that same replacement with a
    new access token, or None.

    Two things send the old token again: a page reloaded while its refresh
    request was in flight never stores the replacement, and two tabs sharing a
    session (Chrome's "Duplicate tab") can refresh at the same moment. Handing
    out the same replacement keeps a single chain of tokens, and every tab ends
    up holding a valid one. Using the replacement, logging out with it or a
    password reset blacklists it, which ends the grace period early.
    """
    try:
        payload = token_backend.decode(raw_refresh, verify=True)
    except TokenBackendError:
        return None
    if payload.get(jwt_settings.TOKEN_TYPE_CLAIM) != RefreshToken.token_type:
        return None

    replaced_by = cache.get(ROTATION_CACHE_KEY.format(payload.get(jwt_settings.JTI_CLAIM)))
    if replaced_by is None:
        return None
    outstanding = OutstandingToken.objects.select_related("user").filter(jti=replaced_by).first()
    if outstanding is None or not jwt_settings.USER_AUTHENTICATION_RULE(outstanding.user):
        return None
    try:
        # Fails once the replacement is blacklisted, that is, once it has been used.
        replacement = RefreshToken(outstanding.token)
    except TokenError:
        return None
    return {"access": str(replacement.access_token), "refresh": outstanding.token}
