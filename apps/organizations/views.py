from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.generics import CreateAPIView, GenericAPIView, RetrieveAPIView
from rest_framework.mixins import CreateModelMixin, ListModelMixin, RetrieveModelMixin
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import GenericViewSet

from apps.accounts.serializers import DetailSerializer
from apps.accounts.views import NOT_AUTHENTICATED_401, TOO_MANY_REQUESTS_429

from . import services
from .mixins import OrganizationContextMixin, OrganizationScopedMixin
from .models import EMPLOYEE_ROLES, Invitation, Membership
from .permissions import IsOrganizationAdmin, IsOrganizationMember, IsOrganizationStaff
from .serializers import (
    EMAIL_UNAVAILABLE,
    REGISTRATION_SUCCESS,
    CompanyRegistrationSerializer,
    CurrentMembershipSerializer,
    EmailVerificationSerializer,
    EmployeeFilterSerializer,
    EmployeeRoleSerializer,
    EmployeeSerializer,
    InvitationAcceptSerializer,
    InvitationCheckSerializer,
    InvitationFilterSerializer,
    InvitationSerializer,
    OrganizationSummarySerializer,
)

ORGANIZATIONS_TAG = "organizations"
EMPLOYEES_TAG = "employees"
INVITATIONS_TAG = "invitations"

ADMIN_ONLY = (
    "\n\n**Access:** JWT access token and an active `ADMIN` membership in the "
    "organization named by `organization_slug`."
)
STAFF_ONLY = (
    "\n\n**Access:** JWT access token and an active `ADMIN` or `AGENT` membership "
    "in the organization named by `organization_slug`."
)

FORBIDDEN_403 = OpenApiResponse(
    response=DetailSerializer,
    description="Not an active member of this organization, or not a Company Admin.",
    examples=[
        OpenApiExample(
            "Not a member", value={"detail": "You are not an active member of this organization."}
        ),
        OpenApiExample(
            "Not an admin", value={"detail": "You do not have permission to perform this action."}
        ),
    ],
)

NOT_FOUND_404 = OpenApiResponse(
    response=DetailSerializer,
    description="Unknown or inactive organization, or no such record in this organization.",
    examples=[OpenApiExample("Unknown organization", value={"detail": "Organization not found."})],
)

LAST_ADMIN_400 = OpenApiResponse(
    description="The change would leave the organization without an active Company Admin.",
    examples=[
        OpenApiExample("Last admin", value={"non_field_errors": [services.LAST_ACTIVE_ADMIN]}),
    ],
)

ADMIN_ERRORS = {
    401: NOT_AUTHENTICATED_401,
    403: FORBIDDEN_403,
    404: NOT_FOUND_404,
    429: TOO_MANY_REQUESTS_429,
}

# Adding staff (inviting, accepting, reactivating) is refused once the plan's
# staff limit is reached or the subscription has ended.
STAFF_LIMIT_403 = OpenApiResponse(
    response=DetailSerializer,
    description=(
        "Not a Company Admin of this organization, or its plan allows no more staff, "
        "or its DeskFlow subscription has ended."
    ),
    examples=[
        *FORBIDDEN_403.examples,
        OpenApiExample(
            "Staff limit",
            value={
                "detail": "Your plan allows 5 active staff members, counting pending invitations. "
                "Deactivate an employee or revoke an invitation first."
            },
        ),
    ],
)
READ_ONLY_403 = "\n\nRefused with 403 while the organization's DeskFlow subscription has ended (read-only)."
STAFF_LIMIT_NOTE = (
    "\n\nRefused with 403 when the organization's plan allows no more staff (active "
    "employees and pending invitations count) or its subscription has ended."
)

STAFF_ERRORS = {
    **ADMIN_ERRORS,
    403: OpenApiResponse(
        response=DetailSerializer,
        description="Not an active member of this organization, or a customer.",
        examples=FORBIDDEN_403.examples,
    ),
}


def business_rule_error(exc):
    return ValidationError({api_settings.NON_FIELD_ERRORS_KEY: [str(exc)]})


@extend_schema_view(
    post=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Register a company",
        description=(
            "Public sign-up for a new organisation. Creates the organisation, its "
            "Company Admin user and an `ADMIN` membership in one transaction.\n\n"
            "The Company Admin starts **inactive** and receives an email with a "
            "verification link (valid 24 hours). After verifying at "
            "`/api/v1/organizations/verify-email/` they log in at `/api/v1/auth/login/`.\n\n"
            "The organisation's `slug` is generated from its name and made unique "
            "with a numeric suffix (`acme`, `acme-2`, ...). Company names don't need "
            "to be unique; admin emails do."
        ),
        responses={
            201: OpenApiResponse(
                response=CompanyRegistrationSerializer,
                description="Company registered; email verification pending.",
                examples=[
                    OpenApiExample(
                        "Registered",
                        value={
                            "message": REGISTRATION_SUCCESS,
                            "organization": {
                                "name": "Acme Support",
                                "slug": "acme-support",
                                "email": "support@acme.com",
                                "portal_url": "http://localhost:5173/portal/acme-support",
                            },
                            "admin": {"email": "jane@acme.com", "verification_required": True},
                        },
                    ),
                ],
            ),
            400: OpenApiResponse(
                description="Validation failed. Errors are keyed by field name.",
                examples=[
                    OpenApiExample("Email unavailable", value={"admin_email": [EMAIL_UNAVAILABLE]}),
                    OpenApiExample(
                        "Password mismatch",
                        value={"confirm_password": ["Passwords do not match."]},
                    ),
                    OpenApiExample(
                        "Weak password",
                        value={
                            "password": [
                                "This password is too short. It must contain at least 8 characters.",
                                "This password is too common.",
                            ]
                        },
                    ),
                ],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
@method_decorator(sensitive_post_parameters("password", "confirm_password"), name="dispatch")
class CompanyRegistrationView(CreateAPIView):
    serializer_class = CompanyRegistrationSerializer
    # Public endpoint: a stale token in the Authorization header must not cause a 401.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "registration"


class EmailVerificationView(GenericAPIView):
    serializer_class = EmailVerificationSerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "email_verification"

    @extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Verify a Company Admin's email",
        description=(
            "Activate a newly registered Company Admin using the `token` from their "
            "verification email. Tokens expire after 24 hours and work only once. "
            "This does not log the user in."
        ),
        responses={
            200: OpenApiResponse(
                response=DetailSerializer,
                description="Email verified; the account is now active.",
                examples=[
                    OpenApiExample(
                        "Verified",
                        value={"detail": "Your email has been verified. You can now log in."},
                    ),
                ],
            ),
            400: OpenApiResponse(
                description="The token is missing, invalid, expired or already used.",
                examples=[
                    OpenApiExample("Expired", value={"token": ["This verification link has expired."]}),
                    OpenApiExample(
                        "Already used",
                        value={"token": ["This email address has already been verified."]},
                    ),
                ],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    )
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Your email has been verified. You can now log in."},
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    get=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Get my membership",
        description=(
            "Your active membership in the organization: its ID, your role and the "
            "organization's name. Frontends use it after login to choose what to show; "
            "every endpoint still checks the membership itself."
            "\n\n**Access:** JWT access token and an active membership, in any role, in "
            "the organization named by `organization_slug`."
        ),
        responses={
            200: CurrentMembershipSerializer,
            401: NOT_AUTHENTICATED_401,
            403: OpenApiResponse(
                response=DetailSerializer,
                description="Not an active member of this organization.",
                examples=FORBIDDEN_403.examples[:1],
            ),
            404: NOT_FOUND_404,
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
class CurrentMembershipView(OrganizationContextMixin, RetrieveAPIView):
    serializer_class = CurrentMembershipSerializer
    permission_classes = [IsOrganizationMember]
    throttle_scope = "user"

    def get_object(self):
        return self.request.membership


@extend_schema_view(
    get=extend_schema(
        tags=[ORGANIZATIONS_TAG],
        summary="Get a company's portal details",
        description=(
            "The organization's name, for its customer support portal. Unknown and "
            "inactive organizations get the same 404.\n\n**Access:** public; no authentication."
        ),
        responses={200: OrganizationSummarySerializer, 404: NOT_FOUND_404, 429: TOO_MANY_REQUESTS_429},
    ),
)
class PublicOrganizationView(OrganizationContextMixin, RetrieveAPIView):
    serializer_class = OrganizationSummarySerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "user"

    def get_object(self):
        return self.organization


@extend_schema_view(
    list=extend_schema(
        tags=[EMPLOYEES_TAG],
        summary="List employees",
        description=(
            "Company Admins and Support Agents of the organization, active and "
            "deactivated. Customers are never included. Paginated (20 per page)."
            "\n\n`search` matches first name, last name and email (all words must match)."
            " Support Agents can read the list to choose ticket assignees; changing "
            "employees stays with Company Admins."
            + STAFF_ONLY
        ),
        parameters=[EmployeeFilterSerializer],
        responses={
            200: EmployeeSerializer,
            400: OpenApiResponse(
                description="Invalid filter value.",
                examples=[OpenApiExample("Bad role", value={"role": ['"CUSTOMER" is not a valid choice.']})],
            ),
            **STAFF_ERRORS,
        },
    ),
    retrieve=extend_schema(
        tags=[EMPLOYEES_TAG],
        summary="Get an employee",
        description="One employee membership of the organization." + STAFF_ONLY,
        responses={200: EmployeeSerializer, **STAFF_ERRORS},
    ),
)
class EmployeeViewSet(OrganizationScopedMixin, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """
    Employee management for Company Admins; Support Agents may only read the
    list. Records are Memberships with an employee role; deactivating one
    never touches the user's account.
    """

    queryset = (
        Membership.objects.filter(role__in=EMPLOYEE_ROLES)
        .select_related("user")
        .order_by("user__first_name", "user__last_name", "pk")
    )
    serializer_class = EmployeeSerializer
    permission_classes = [IsOrganizationAdmin]
    throttle_scope = "user"
    lookup_url_kwarg = "membership_id"
    lookup_value_converter = "int"
    filter_backends = [SearchFilter]
    search_fields = ["user__first_name", "user__last_name", "user__email"]

    def get_permissions(self):
        # Agents need the employee list to pick ticket assignees.
        if self.action in ("list", "retrieve"):
            return [IsOrganizationStaff()]
        return super().get_permissions()

    def get_queryset(self):
        employees = super().get_queryset()
        if self.action == "list":
            filters = EmployeeFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            employees = employees.filter(**filters.validated_data)
        return employees

    @extend_schema(
        tags=[EMPLOYEES_TAG],
        summary="Change an employee's role",
        description=(
            "Switch an employee between `ADMIN` and `AGENT`. Customers can't be "
            "given employee roles here. The organization's last active Company "
            "Admin can't be demoted." + ADMIN_ONLY
        ),
        request=EmployeeRoleSerializer,
        responses={200: EmployeeSerializer, 400: LAST_ADMIN_400, **ADMIN_ERRORS},
    )
    @action(detail=True, methods=["patch"], serializer_class=EmployeeRoleSerializer)
    def role(self, request, *args, **kwargs):
        membership = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            membership = services.change_membership_role(membership, serializer.validated_data["role"])
        except services.LastActiveAdminError as exc:
            raise business_rule_error(exc) from None
        return Response(EmployeeSerializer(membership).data)

    @extend_schema(
        tags=[EMPLOYEES_TAG],
        summary="Deactivate an employee",
        description=(
            "Remove the employee's access to this organization. Their user account "
            "and memberships in other organizations stay active. Repeating the call "
            "has no further effect. The last active Company Admin can't be "
            "deactivated." + ADMIN_ONLY
        ),
        request=None,
        responses={200: EmployeeSerializer, 400: LAST_ADMIN_400, **ADMIN_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        try:
            membership = services.deactivate_membership(self.get_object())
        except services.LastActiveAdminError as exc:
            raise business_rule_error(exc) from None
        return Response(self.get_serializer(membership).data)

    @extend_schema(
        tags=[EMPLOYEES_TAG],
        summary="Reactivate an employee",
        description=(
            "Restore a deactivated employee's access to this organization, with "
            "their previous role. Refused with 403 when the organization's plan "
            "allows no more active staff or its subscription has ended." + ADMIN_ONLY
        ),
        request=None,
        responses={200: EmployeeSerializer, **ADMIN_ERRORS, 403: STAFF_LIMIT_403},
    )
    @action(detail=True, methods=["post"])
    def reactivate(self, request, *args, **kwargs):
        membership = services.reactivate_membership(self.get_object())
        return Response(self.get_serializer(membership).data)


INVITATION_STATE_400 = OpenApiResponse(
    description="The invitation was already accepted or revoked, or the email can no longer be invited.",
    examples=[
        OpenApiExample(
            "Already accepted", value={"non_field_errors": ["This invitation has already been accepted."]}
        ),
    ],
)


@extend_schema_view(
    list=extend_schema(
        tags=[INVITATIONS_TAG],
        summary="List invitations",
        description=(
            "Employee invitations sent by this organization, newest first. Paginated "
            "(20 per page). Pending invitations past their expiry time are shown as "
            "`EXPIRED`." + ADMIN_ONLY
        ),
        parameters=[InvitationFilterSerializer],
        responses={
            200: InvitationSerializer,
            400: OpenApiResponse(description="Invalid filter value."),
            **ADMIN_ERRORS,
        },
    ),
    create=extend_schema(
        tags=[INVITATIONS_TAG],
        summary="Invite an employee",
        description=(
            "Invite someone by email as `ADMIN` or `AGENT`. They receive a link "
            "valid for 72 hours. The email may already have a DeskFlow account "
            "(for example in another organization); the membership is created only "
            "when the invitation is accepted. The response never contains the "
            "invitation token.\n\nLimited to 10 invitations (including resends) per "
            "hour per admin." + STAFF_LIMIT_NOTE + ADMIN_ONLY
        ),
        responses={
            201: InvitationSerializer,
            400: OpenApiResponse(
                description="Invalid email or role, the email belongs to a member, or a "
                "pending invitation already exists for it.",
                examples=[
                    OpenApiExample("Already a member", value={"email": [services.EMAIL_ALREADY_MEMBER]}),
                    OpenApiExample("Pending", value={"email": [services.PENDING_INVITATION_EXISTS]}),
                    OpenApiExample("Customer role", value={"role": ['"CUSTOMER" is not a valid choice.']}),
                ],
            ),
            **ADMIN_ERRORS,
            403: STAFF_LIMIT_403,
        },
    ),
)
class InvitationViewSet(OrganizationScopedMixin, ListModelMixin, CreateModelMixin, GenericViewSet):
    queryset = Invitation.objects.select_related("invited_by").order_by("-created_at", "-pk")
    serializer_class = InvitationSerializer
    permission_classes = [IsOrganizationAdmin]
    lookup_url_kwarg = "invitation_id"
    lookup_value_converter = "int"

    def get_throttles(self):
        # Actions that send an invitation email share the stricter
        # "invitation" limit; the others use the general per-user limit.
        self.throttle_scope = "invitation" if self.action in ("create", "resend") else "user"
        return super().get_throttles()

    def get_queryset(self):
        invitations = super().get_queryset()
        if self.action == "list":
            filters = InvitationFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            invitations = invitations.filter(**filters.validated_data)
        return invitations

    def list(self, request, *args, **kwargs):
        self.organization.invitations.expire_overdue()
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(organization=self.organization, invited_by=self.request.user)

    @extend_schema(
        tags=[INVITATIONS_TAG],
        summary="Resend an invitation",
        description=(
            "Email a new link for a pending or expired invitation. The previous "
            "link stops working and the 72-hour expiry starts again. Counts towards "
            "the invitation rate limit." + STAFF_LIMIT_NOTE + ADMIN_ONLY
        ),
        request=None,
        responses={200: InvitationSerializer, 400: INVITATION_STATE_400, **ADMIN_ERRORS, 403: STAFF_LIMIT_403},
    )
    @action(detail=True, methods=["post"])
    def resend(self, request, *args, **kwargs):
        try:
            invitation = services.resend_invitation(self.get_object())
        except services.InvitationError as exc:
            raise business_rule_error(exc) from None
        return Response(self.get_serializer(invitation).data)

    @extend_schema(
        tags=[INVITATIONS_TAG],
        summary="Revoke an invitation",
        description=(
            "Cancel a pending or expired invitation so its link can never be used." + ADMIN_ONLY
        ),
        request=None,
        responses={200: InvitationSerializer, 400: INVITATION_STATE_400, **ADMIN_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def revoke(self, request, *args, **kwargs):
        try:
            invitation = services.revoke_invitation(self.get_object())
        except services.InvitationError as exc:
            raise business_rule_error(exc) from None
        return Response(self.get_serializer(invitation).data)


@extend_schema_view(
    post=extend_schema(
        tags=[INVITATIONS_TAG],
        summary="Check an invitation link",
        description=(
            "Whether the `token` from an invitation email can still be accepted, so the page can say so "
            "before asking for account details. Nothing is changed. No JWT is needed. Limited to 30 "
            "checks per hour per IP address."
        ),
        responses={
            204: OpenApiResponse(description="The invitation can still be accepted."),
            400: OpenApiResponse(
                description="Invalid, expired, revoked or used token.",
                examples=[OpenApiExample("Expired", value={"token": ["This invitation has expired."]})],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
@method_decorator(sensitive_post_parameters("token"), name="dispatch")
class InvitationCheckView(GenericAPIView):
    serializer_class = InvitationCheckSerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "link_check"

    def post(self, request, *args, **kwargs):
        self.get_serializer(data=request.data).is_valid(raise_exception=True)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    post=extend_schema(
        tags=[INVITATIONS_TAG],
        summary="Accept an invitation",
        description=(
            "Accept an employee invitation with the `token` from the invitation email.\n\n"
            "- **Existing account:** send a JWT access token for the invited email "
            "address and only `token`. The membership is added; other memberships "
            "are unchanged.\n"
            "- **New account:** send no JWT, plus `first_name`, `last_name`, "
            "`password` and `confirm_password`. An active account is created for "
            "the invited email address. Log in afterwards at `/api/v1/auth/login/`.\n\n"
            "Tokens expire after 72 hours and work only once. If the invited email "
            "already has an account, it must log in to accept; inactive or unverified "
            "accounts are never activated here.\n\nRefused with 403 when the "
            "organization's plan allows no more active staff or its subscription has ended."
        ),
        responses={
            201: OpenApiResponse(
                response=InvitationAcceptSerializer,
                description="Invitation accepted; membership created.",
                examples=[
                    OpenApiExample(
                        "Accepted",
                        value={
                            "message": "Invitation accepted.",
                            "organization": {
                                "name": "Acme Support",
                                "slug": "acme-support",
                                "email": "support@acme.com",
                                "portal_url": "http://localhost:5173/portal/acme-support",
                            },
                            "role": "AGENT",
                        },
                    ),
                ],
            ),
            400: OpenApiResponse(
                description="Invalid, expired, revoked or used token; missing or weak "
                "account details; existing account (log in instead); already a member.",
                examples=[
                    OpenApiExample("Expired", value={"token": ["This invitation has expired."]}),
                    OpenApiExample("Used", value={"token": ["This invitation has already been used."]}),
                    OpenApiExample(
                        "Existing account", value={"non_field_errors": [services.ACCOUNT_EXISTS]}
                    ),
                    OpenApiExample(
                        "Password mismatch", value={"confirm_password": ["Passwords do not match."]}
                    ),
                ],
            ),
            401: NOT_AUTHENTICATED_401,
            403: OpenApiResponse(
                response=DetailSerializer,
                description=(
                    "The logged-in account's email isn't the invited one, or the organization's "
                    "plan allows no more staff, or its subscription has ended."
                ),
                examples=[
                    OpenApiExample(
                        "Different account",
                        value={"detail": "This invitation was sent to a different email address."},
                    ),
                    OpenApiExample(
                        "Staff limit",
                        value={
                            "detail": "This organization's plan allows 5 active staff members, "
                            "and all of them are in use."
                        },
                    ),
                ],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
@method_decorator(sensitive_post_parameters("token", "password", "confirm_password"), name="dispatch")
class InvitationAcceptView(CreateAPIView):
    serializer_class = InvitationAcceptSerializer
    # JWT authentication stays on: a valid token selects the existing-account
    # flow, no token the new-account flow.
    permission_classes = [AllowAny]
    throttle_scope = "invitation_accept"
