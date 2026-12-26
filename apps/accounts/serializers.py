from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import (
    TokenRefreshSerializer as SimpleJWTTokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken

from . import services

User = get_user_model()


class TokenRefreshSerializer(SimpleJWTTokenRefreshSerializer):
    """
    Simple JWT's refresh serializer, with two changes:

    - A token whose user was deleted gets a 401. Simple JWT 5.5 lets
      User.DoesNotExist escape, causing a 500.
    - A token rotated moments ago is accepted again while its replacement is
      unused (see services.refresh_rotated_token). Requests with the same
      token are handled one after the other (services.lock_refresh_token).
    """

    def validate(self, attrs):
        with transaction.atomic():
            services.lock_refresh_token(attrs["refresh"])
            try:
                data = super().validate(attrs)
            except User.DoesNotExist:
                raise AuthenticationFailed(
                    self.error_messages["no_active_account"], "no_active_account"
                ) from None
            except TokenError:
                data = services.refresh_rotated_token(attrs["refresh"])
                if data is None:
                    raise
            else:
                services.remember_rotation(attrs["refresh"], data["refresh"])
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True)

    def validate_refresh(self, value):
        # Creating the token verifies its signature, expiry, type and blacklist status.
        try:
            return RefreshToken(value)
        except TokenError as exc:
            raise serializers.ValidationError(str(exc.args[0])) from None

    def validate(self, attrs):
        """Users may only revoke refresh tokens that were issued to them."""
        token_user_id = attrs["refresh"].payload.get(jwt_settings.USER_ID_CLAIM)
        user = self.context["request"].user
        if str(token_user_id) != str(getattr(user, jwt_settings.USER_ID_FIELD)):
            raise PermissionDenied(_("This refresh token does not belong to you."))
        return attrs

    def save(self, **kwargs):
        self.validated_data["refresh"].blacklist()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def save(self, **kwargs):
        services.request_password_reset(self.validated_data["email"])


class PasswordResetConfirmSerializer(serializers.Serializer):
    default_error_messages = {
        "invalid_link": _("The password reset link is invalid or has expired."),
    }

    uid = serializers.CharField(write_only=True)
    token = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        # An unknown uid and a bad or expired token get the same error, so the
        # endpoint can't be used to discover accounts.
        user = services.get_user_from_uid(attrs["uid"])
        if user is None or not default_token_generator.check_token(user, attrs["token"]):
            self.fail("invalid_link")

        try:
            password_validation.validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from None

        attrs["user"] = user
        return attrs

    def save(self, **kwargs):
        services.reset_password(self.validated_data["user"], self.validated_data["new_password"])


class CurrentUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "is_active", "date_joined")
        read_only_fields = fields


class DetailSerializer(serializers.Serializer):
    """Used only in the API docs, for {"detail": "..."} message responses."""

    detail = serializers.CharField(read_only=True)
