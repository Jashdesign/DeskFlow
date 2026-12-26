import re

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.settings import api_settings

from . import services
from .models import EMPLOYEE_ROLE_CHOICES, Invitation, InvitationStatus, Membership, Organization

User = get_user_model()

REGISTRATION_SUCCESS = "Company registration successful. Please verify your email."
# Deliberately vague: it must not reveal anything about the existing account.
EMAIL_UNAVAILABLE = (
    "This email address can't be used to register a company. "
    "If you already have an account, log in instead."
)
PHONE_SEPARATORS = re.compile(r"[\s().-]")
PHONE_NUMBER = re.compile(r"\+?\d{7,15}")


def validate_new_password(password, confirm_password, user):
    """
    ``user`` is an unsaved User, so the similarity validator can compare the
    password against the person's name and email.
    """
    if password != confirm_password:
        raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
    try:
        password_validation.validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)}) from None


class RegisteredOrganizationSerializer(serializers.ModelSerializer):
    portal_url = serializers.CharField(read_only=True)

    class Meta:
        model = Organization
        fields = ("name", "slug", "email", "portal_url")


class OrganizationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ("name", "slug")
        read_only_fields = fields


class CurrentMembershipSerializer(serializers.ModelSerializer):
    organization = OrganizationSummarySerializer(read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "role", "organization")
        read_only_fields = fields


class RegisteredAdminSerializer(serializers.ModelSerializer):
    verification_required = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("email", "verification_required")

    def get_verification_required(self, user) -> bool:
        return not user.is_active


class CompanyRegistrationSerializer(serializers.Serializer):
    """Validates a company sign-up and represents the resulting admin Membership."""

    company_name = serializers.CharField(max_length=255, write_only=True)
    company_email = serializers.EmailField(max_length=254, write_only=True)
    contact_number = serializers.CharField(
        max_length=30, required=False, allow_blank=True, write_only=True
    )
    website = serializers.URLField(max_length=200, required=False, allow_blank=True, write_only=True)
    admin_first_name = serializers.CharField(max_length=150, write_only=True)
    admin_last_name = serializers.CharField(max_length=150, write_only=True)
    admin_email = serializers.EmailField(max_length=254, write_only=True)
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )
    confirm_password = serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )

    message = serializers.SerializerMethodField()
    organization = RegisteredOrganizationSerializer(read_only=True)
    admin = RegisteredAdminSerializer(source="user", read_only=True)

    def get_message(self, membership) -> str:
        return REGISTRATION_SUCCESS

    def validate_company_email(self, value):
        return value.lower()

    def validate_admin_email(self, value):
        email = User.objects.normalize_email(value)
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError(EMAIL_UNAVAILABLE)
        return email

    def validate_contact_number(self, value):
        if not value:
            return ""
        number = PHONE_SEPARATORS.sub("", value)
        if not PHONE_NUMBER.fullmatch(number):
            raise serializers.ValidationError(
                "Enter a valid phone number: 7 to 15 digits, optionally starting with +."
            )
        return number

    def validate(self, attrs):
        admin = User(
            email=attrs["admin_email"],
            first_name=attrs["admin_first_name"],
            last_name=attrs["admin_last_name"],
        )
        validate_new_password(attrs["password"], attrs.pop("confirm_password"), admin)
        return attrs

    def create(self, validated_data):
        try:
            return services.register_company(**validated_data)
        except services.EmailAlreadyRegistered:
            # A concurrent registration claimed the email after validation.
            raise serializers.ValidationError({"admin_email": [EMAIL_UNAVAILABLE]}) from None


class EmailVerificationSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)

    def save(self, **kwargs):
        try:
            services.verify_email(self.validated_data["token"])
        except services.InvalidVerificationToken as exc:
            raise serializers.ValidationError({"token": [str(exc)]}) from None


class EmployeeSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    role = serializers.ChoiceField(choices=EMPLOYEE_ROLE_CHOICES, read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "email", "first_name", "last_name", "role", "is_active", "created_at", "updated_at")
        read_only_fields = fields


class EmployeeFilterSerializer(serializers.Serializer):
    role = serializers.ChoiceField(
        choices=EMPLOYEE_ROLE_CHOICES, required=False, help_text="Only employees with this role."
    )
    is_active = serializers.BooleanField(
        required=False, help_text="`true` for active memberships, `false` for deactivated ones."
    )


class EmployeeRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=EMPLOYEE_ROLE_CHOICES)


class InvitationSerializer(serializers.ModelSerializer):
    invited_by = serializers.EmailField(source="invited_by.email", read_only=True, allow_null=True)

    class Meta:
        model = Invitation
        fields = (
            "id",
            "email",
            "role",
            "status",
            "invited_by",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "created_at",
            "updated_at",
        )

    def validate_email(self, value):
        return User.objects.normalize_email(value)

    def create(self, validated_data):
        try:
            return services.invite_employee(**validated_data)
        except services.InvitationError as exc:
            raise serializers.ValidationError({"email": [str(exc)]}) from None


class InvitationFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=InvitationStatus.choices, required=False, help_text="Only invitations with this status."
    )


class InvitationCheckSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)

    def validate_token(self, token):
        try:
            services.get_open_invitation(token)
        except services.InvalidInvitationToken as exc:
            raise serializers.ValidationError(str(exc)) from None
        return token


class InvitationAcceptSerializer(serializers.Serializer):
    """
    Accepts an invitation for the logged-in user, or, without a JWT, for a
    new account created from the name and password fields.
    """

    NEW_ACCOUNT_FIELDS = ("first_name", "last_name", "password", "confirm_password")

    token = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=150, required=False, write_only=True)
    last_name = serializers.CharField(max_length=150, required=False, write_only=True)
    password = serializers.CharField(
        required=False, write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )
    confirm_password = serializers.CharField(
        required=False, write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )

    message = serializers.SerializerMethodField()
    organization = RegisteredOrganizationSerializer(read_only=True)
    role = serializers.CharField(read_only=True)

    def get_message(self, membership) -> str:
        return "Invitation accepted."

    def validate(self, attrs):
        # Checked again under a row lock when saving; this gives early errors
        # and the email address for the password checks below.
        try:
            invitation = services.get_open_invitation(attrs["token"])
        except services.InvalidInvitationToken as exc:
            raise serializers.ValidationError({"token": [str(exc)]}) from None

        if self.context["request"].user.is_authenticated:
            return attrs

        missing = {
            field: ["This field is required for a new account."]
            for field in self.NEW_ACCOUNT_FIELDS
            if field not in attrs
        }
        if missing:
            raise serializers.ValidationError(missing)
        # Only the invitation's recipient holds the token, so this reveals
        # nothing to anyone else.
        if User.objects.filter(email__iexact=invitation.email).exists():
            raise serializers.ValidationError(services.ACCOUNT_EXISTS)

        new_user = User(
            email=invitation.email, first_name=attrs["first_name"], last_name=attrs["last_name"]
        )
        validate_new_password(attrs["password"], attrs.pop("confirm_password"), new_user)
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        try:
            if user.is_authenticated:
                return services.accept_invitation(validated_data["token"], user)
            return services.accept_invitation_with_new_account(
                validated_data["token"],
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
                password=validated_data["password"],
            )
        except services.InvalidInvitationToken as exc:
            raise serializers.ValidationError({"token": [str(exc)]}) from None
        except services.InvitationForAnotherAccount:
            raise PermissionDenied("This invitation was sent to a different email address.") from None
        except services.InvitationError as exc:
            raise serializers.ValidationError({api_settings.NON_FIELD_ERRORS_KEY: [str(exc)]}) from None
