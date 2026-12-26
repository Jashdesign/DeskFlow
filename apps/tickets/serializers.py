from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.settings import api_settings

from apps.organizations.models import EMPLOYEE_ROLES, Membership, MembershipRole
from apps.organizations.serializers import validate_new_password

from . import services
from .models import (
    Category,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketHistory,
    TicketPriority,
    TicketStatus,
)
from .validators import validate_attachment

User = get_user_model()

CATEGORY_NAME_TAKEN = "A category with this name already exists."
MAX_ATTACHMENTS = 5


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_name(self, value):
        name = " ".join(value.split())
        others = Category.objects.filter(organization=self.context["request"].organization, name__iexact=name)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(CATEGORY_NAME_TAKEN)
        return name

    def save(self, **kwargs):
        # A simultaneous request can pass the check above too; the unique
        # constraint then rejects the second write.
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError:
            raise serializers.ValidationError({"name": [CATEGORY_NAME_TAKEN]}) from None


class CategorySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name")
        read_only_fields = fields


class CategoryField(serializers.PrimaryKeyRelatedField):
    """The ID of an active category of the organisation in the URL."""

    default_error_messages = {"does_not_exist": "Select an active category of this organization."}

    def get_queryset(self):
        return super().get_queryset().filter(organization=self.context["request"].organization, is_active=True)


class AssigneeField(serializers.PrimaryKeyRelatedField):
    """The membership ID of an active Company Admin or Support Agent of the organisation."""

    default_error_messages = {
        "does_not_exist": "Select an active Company Admin or Support Agent of this organization."
    }

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(
                organization=self.context["request"].organization,
                role__in=EMPLOYEE_ROLES,
                is_active=True,
                user__is_active=True,
            )
            .select_related("user")
        )


class AttachmentListField(serializers.ListField):
    child = serializers.FileField(validators=[validate_attachment])

    def __init__(self, **kwargs):
        kwargs.setdefault(
            "help_text",
            f"Up to {MAX_ATTACHMENTS} files of at most 10 MB each: PDF, PNG, JPG, GIF, TXT, "
            "CSV, DOCX or XLSX. Send the request as multipart/form-data to include files.",
        )
        super().__init__(
            max_length=MAX_ATTACHMENTS,
            required=False,
            write_only=True,
            error_messages={"max_length": f"Attach at most {MAX_ATTACHMENTS} files."},
            **kwargs,
        )


class MemberSummarySerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "email", "first_name", "last_name")
        read_only_fields = fields


class AttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketAttachment
        fields = ("id", "original_name", "content_type", "size", "created_at")
        read_only_fields = fields


class StaffCommentSerializer(serializers.ModelSerializer):
    author = MemberSummarySerializer(read_only=True)
    attachments = AttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = TicketComment
        fields = ("id", "author", "body", "is_internal", "created_at", "attachments")
        read_only_fields = fields


class CustomerCommentSerializer(serializers.ModelSerializer):
    """A public comment as the customer sees it: no staff email addresses."""

    author_name = serializers.SerializerMethodField()
    from_support = serializers.SerializerMethodField()
    attachments = AttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = TicketComment
        fields = ("id", "author_name", "from_support", "body", "created_at", "attachments")
        read_only_fields = fields

    def get_from_support(self, comment) -> bool:
        return comment.author.role != MembershipRole.CUSTOMER

    def get_author_name(self, comment) -> str:
        fallback = "Support team" if self.get_from_support(comment) else "Customer"
        return comment.author.user.get_full_name() or fallback


class StaffCommentCreateSerializer(serializers.Serializer):
    body = serializers.CharField()
    is_internal = serializers.BooleanField(
        default=False, help_text="`true` for an internal note that customers never see."
    )
    attachments = AttachmentListField()


class CustomerCommentCreateSerializer(serializers.Serializer):
    body = serializers.CharField()
    attachments = AttachmentListField()


class StaffTicketListSerializer(serializers.ModelSerializer):
    category = CategorySummarySerializer(read_only=True, allow_null=True)
    customer = MemberSummarySerializer(read_only=True)
    assigned_to = MemberSummarySerializer(read_only=True, allow_null=True)

    class Meta:
        model = Ticket
        fields = (
            "number",
            "subject",
            "status",
            "priority",
            "category",
            "customer",
            "assigned_to",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class TicketAttachmentsMixin(serializers.Serializer):
    attachments = serializers.SerializerMethodField(help_text="Files added when the ticket was created.")

    @extend_schema_field(AttachmentSerializer(many=True))
    def get_attachments(self, ticket):
        # Comment attachments are listed with their comment.
        files = [attachment for attachment in ticket.attachments.all() if attachment.comment_id is None]
        return AttachmentSerializer(files, many=True).data


class StaffTicketDetailSerializer(TicketAttachmentsMixin, StaffTicketListSerializer):
    comments = StaffCommentSerializer(
        many=True, read_only=True, help_text="Public replies and internal notes, oldest first."
    )

    class Meta(StaffTicketListSerializer.Meta):
        fields = (
            "number",
            "subject",
            "description",
            "status",
            "priority",
            "category",
            "customer",
            "assigned_to",
            "created_at",
            "updated_at",
            "attachments",
            "comments",
        )
        read_only_fields = fields


class StaffTicketUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=TicketStatus.choices, required=False)
    priority = serializers.ChoiceField(choices=TicketPriority.choices, required=False)
    category = CategoryField(
        queryset=Category.objects.all(), required=False, allow_null=True, help_text="`null` removes the category."
    )
    assigned_to = AssigneeField(
        queryset=Membership.objects.all(),
        required=False,
        allow_null=True,
        help_text="Membership ID of a Company Admin or Support Agent; `null` unassigns.",
    )


class StaffTicketFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=TicketStatus.choices, required=False, help_text="Only tickets with this status."
    )
    priority = serializers.ChoiceField(
        choices=TicketPriority.choices, required=False, help_text="Only tickets with this priority."
    )
    category = serializers.IntegerField(
        min_value=1, required=False, source="category_id", help_text="Only tickets in this category (ID)."
    )
    assigned_to = serializers.IntegerField(
        min_value=1,
        required=False,
        source="assigned_to_id",
        help_text="Only tickets assigned to this employee (membership ID).",
    )
    unassigned = serializers.BooleanField(
        required=False,
        source="assigned_to__isnull",
        help_text="`true` for unassigned tickets, `false` for assigned ones.",
    )

    def validate(self, attrs):
        if "assigned_to_id" in attrs and attrs.get("assigned_to__isnull"):
            raise serializers.ValidationError("Use either assigned_to or unassigned=true, not both.")
        return attrs


class CustomerTicketFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=TicketStatus.choices, required=False, help_text="Only tickets with this status."
    )


class TicketHistorySerializer(serializers.ModelSerializer):
    actor = MemberSummarySerializer(read_only=True, allow_null=True)

    class Meta:
        model = TicketHistory
        fields = ("id", "event", "old_value", "new_value", "actor", "created_at")
        read_only_fields = fields


class CustomerTicketListSerializer(serializers.ModelSerializer):
    category = CategorySummarySerializer(read_only=True, allow_null=True)

    class Meta:
        model = Ticket
        fields = ("number", "subject", "status", "category", "created_at", "updated_at")
        read_only_fields = fields


class CustomerTicketSerializer(TicketAttachmentsMixin, CustomerTicketListSerializer):
    """Never includes internal notes, their files, the assignee, priority or history."""

    comments = serializers.SerializerMethodField(help_text="Public replies, oldest first.")

    class Meta(CustomerTicketListSerializer.Meta):
        fields = (
            "number",
            "subject",
            "description",
            "status",
            "category",
            "created_at",
            "updated_at",
            "attachments",
            "comments",
        )
        read_only_fields = fields

    @extend_schema_field(CustomerCommentSerializer(many=True))
    def get_comments(self, ticket):
        # Filtered here rather than in the view, so internal notes can't
        # reach a customer through a queryset that forgot to exclude them.
        public = [comment for comment in ticket.comments.all() if not comment.is_internal]
        return CustomerCommentSerializer(public, many=True).data


class CustomerTicketCreateSerializer(serializers.Serializer):
    subject = serializers.CharField(max_length=200)
    description = serializers.CharField()
    category = CategoryField(queryset=Category.objects.all(), required=False, allow_null=True)
    attachments = AttachmentListField()


class TicketSubmissionSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    category = CategoryField(queryset=Category.objects.all(), required=False, allow_null=True)
    subject = serializers.CharField(max_length=200)
    description = serializers.CharField()

    def validate_email(self, value):
        return User.objects.normalize_email(value)


class TicketSubmissionCheckSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)

    def validate_token(self, token):
        try:
            services.get_open_submission(self.context["request"].organization, token)
        except services.InvalidSubmissionToken as exc:
            raise serializers.ValidationError(str(exc)) from None
        return token


class TicketSubmissionConfirmSerializer(serializers.Serializer):
    """
    Confirms a visitor's request for the logged-in user or, without a JWT,
    for a new account created with the password fields.
    """

    NEW_ACCOUNT_FIELDS = ("password", "confirm_password")

    token = serializers.CharField(write_only=True)
    password = serializers.CharField(
        required=False, write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )
    confirm_password = serializers.CharField(
        required=False, write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )

    def validate(self, attrs):
        # Checked again under a row lock when saving; this gives early errors
        # and the account details for the password checks below.
        request = self.context["request"]
        try:
            submission = services.get_open_submission(request.organization, attrs["token"])
        except services.InvalidSubmissionToken as exc:
            raise serializers.ValidationError({"token": [str(exc)]}) from None

        if request.user.is_authenticated:
            return attrs

        missing = {
            field: ["This field is required for a new account."]
            for field in self.NEW_ACCOUNT_FIELDS
            if field not in attrs
        }
        if missing:
            raise serializers.ValidationError(missing)
        # Only the address's owner holds the token, so this reveals nothing
        # to anyone else.
        if User.objects.filter(email__iexact=submission.email).exists():
            raise serializers.ValidationError(services.ACCOUNT_EXISTS)

        new_user = User(email=submission.email, first_name=submission.first_name, last_name=submission.last_name)
        validate_new_password(attrs["password"], attrs.pop("confirm_password"), new_user)
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        try:
            return services.confirm_ticket_request(
                organization=request.organization,
                token=validated_data["token"],
                user=request.user if request.user.is_authenticated else None,
                password=validated_data.get("password"),
            )
        except services.InvalidSubmissionToken as exc:
            raise serializers.ValidationError({"token": [str(exc)]}) from None
        except services.SubmissionForAnotherAccount:
            raise PermissionDenied("This request was made with a different email address.") from None
        except services.TicketPermissionError as exc:
            raise PermissionDenied(str(exc)) from None
        except services.SubmissionAccountExists as exc:
            raise serializers.ValidationError({api_settings.NON_FIELD_ERRORS_KEY: [str(exc)]}) from None
