from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q, RestrictedError
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.filters import SearchFilter
from rest_framework.generics import GenericAPIView, ListAPIView
from rest_framework.mixins import CreateModelMixin, DestroyModelMixin, ListModelMixin, RetrieveModelMixin
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.serializers import DetailSerializer
from apps.accounts.views import NOT_AUTHENTICATED_401, TOO_MANY_REQUESTS_429
from apps.organizations.mixins import OrganizationContextMixin, OrganizationScopedMixin
from apps.organizations.permissions import IsOrganizationAdmin, IsOrganizationCustomer, IsOrganizationStaff
from apps.organizations.views import (
    ADMIN_ERRORS,
    ADMIN_ONLY,
    NOT_FOUND_404,
    READ_ONLY_403,
    STAFF_ERRORS,
    STAFF_ONLY,
    business_rule_error,
)
from apps.platform_admin import access
from apps.platform_admin.permissions import SubscriptionAllowsChanges

from . import services
from .models import Category, Ticket, TicketComment
from .serializers import (
    CATEGORY_NAME_TAKEN,
    CategorySerializer,
    CategorySummarySerializer,
    CustomerCommentCreateSerializer,
    CustomerCommentSerializer,
    CustomerTicketCreateSerializer,
    CustomerTicketFilterSerializer,
    CustomerTicketListSerializer,
    CustomerTicketSerializer,
    StaffCommentCreateSerializer,
    StaffCommentSerializer,
    StaffTicketDetailSerializer,
    StaffTicketFilterSerializer,
    StaffTicketListSerializer,
    StaffTicketUpdateSerializer,
    TicketHistorySerializer,
    TicketSubmissionCheckSerializer,
    TicketSubmissionConfirmSerializer,
    TicketSubmissionSerializer,
)

CATEGORIES_TAG = "ticket categories"
STAFF_TICKETS_TAG = "tickets"
CUSTOMER_TICKETS_TAG = "customer portal"

CATEGORY_IN_USE = "This category is used by tickets and can't be deleted. Deactivate it instead."
SUBMISSION_RECEIVED = "Check your email to confirm your request."

CUSTOMER_ONLY = (
    "\n\n**Access:** JWT access token and an active `CUSTOMER` membership in the "
    "organization named by `organization_slug`. Customers only see their own "
    "tickets: any other ticket number gets 404."
)
PUBLIC = "\n\n**Access:** public; no authentication."

FILES_403 = " Files are also refused with 403 when the plan doesn't include attachments or has no storage left."
TICKET_LIMIT_403 = (
    "\n\nRefused with 403 while the organization's DeskFlow subscription has ended, or once it has "
    "reached its plan's monthly ticket limit."
)
PLAN_403_EXAMPLES = [
    OpenApiExample("Subscription ended", value={"detail": access.READ_ONLY}),
    OpenApiExample(
        "Monthly ticket limit",
        value={
            "detail": "This organization can't accept new tickets this month: it has reached its plan's "
            "monthly ticket limit."
        },
    ),
]

CUSTOMER_ERRORS = {
    401: NOT_AUTHENTICATED_401,
    403: OpenApiResponse(
        response=DetailSerializer,
        description="Not an active customer of this organization.",
        examples=[
            OpenApiExample(
                "Not a member", value={"detail": "You are not an active member of this organization."}
            ),
        ],
    ),
    404: OpenApiResponse(
        response=DetailSerializer,
        description="Unknown or inactive organization, or not one of your tickets.",
        examples=[OpenApiExample("Not found", value={"detail": "No Ticket matches the given query."})],
    ),
    429: TOO_MANY_REQUESTS_429,
}

ATTACHMENT_400 = OpenApiResponse(
    description="Validation failed. File errors are keyed by the file's position in `attachments`.",
    examples=[
        OpenApiExample("Missing body", value={"body": ["This field is required."]}),
        OpenApiExample(
            "Wrong file type",
            value={"attachments": {"0": ["The file's content doesn't match its file type."]}},
        ),
        OpenApiExample("Too many files", value={"attachments": ["Attach at most 5 files."]}),
    ],
)

TICKET_STATE_400 = OpenApiResponse(
    description="The ticket's status doesn't allow this.",
    examples=[OpenApiExample("Closed", value={"non_field_errors": [services.TICKET_CLOSED]})],
)

DOWNLOAD_200 = OpenApiResponse(
    response=OpenApiTypes.BINARY,
    description=(
        "The file, with `Content-Disposition: attachment` (original file name), "
        "the allowed content type and `X-Content-Type-Options: nosniff`."
    ),
)


def with_conversation(tickets):
    """Load what a ticket detail response shows, in a fixed number of queries."""
    comments = (
        TicketComment.objects.select_related("author__user")
        .prefetch_related("attachments")
        .order_by("created_at", "pk")
    )
    return tickets.prefetch_related(Prefetch("comments", queryset=comments), "attachments")


def attachment_download(attachments, attachment_id):
    """Serve one of ``attachments`` (already limited to what the user may see) as a download."""
    attachment = get_object_or_404(attachments, pk=attachment_id)
    try:
        file = attachment.file.open("rb")
    except FileNotFoundError:
        raise NotFound("This file is no longer available.") from None
    response = FileResponse(
        file, as_attachment=True, filename=attachment.original_name, content_type=attachment.content_type
    )
    # Browsers must not guess a different type (such as HTML) from the content.
    response["X-Content-Type-Options"] = "nosniff"
    return response


CATEGORY_400 = OpenApiResponse(
    description="Missing, too long or duplicate name.",
    examples=[OpenApiExample("Duplicate", value={"name": [CATEGORY_NAME_TAKEN]})],
)


@extend_schema_view(
    list=extend_schema(
        tags=[CATEGORIES_TAG],
        summary="List ticket categories",
        description=(
            "All of the organization's ticket categories, active and inactive, by "
            "name. Paginated (20 per page)." + STAFF_ONLY
        ),
        responses={200: CategorySerializer, **STAFF_ERRORS},
    ),
    create=extend_schema(
        tags=[CATEGORIES_TAG],
        summary="Create a ticket category",
        description=(
            "Names are trimmed and must be unique within the organization, ignoring "
            "letter case. Other organizations can use the same name." + READ_ONLY_403 + ADMIN_ONLY
        ),
        responses={201: CategorySerializer, 400: CATEGORY_400, **ADMIN_ERRORS},
    ),
    partial_update=extend_schema(
        tags=[CATEGORIES_TAG],
        summary="Update a ticket category",
        description=(
            "Rename a category, or set `is_active` to `false` to stop offering it for "
            "new tickets. Tickets that already use it keep it." + READ_ONLY_403 + ADMIN_ONLY
        ),
        responses={200: CategorySerializer, 400: CATEGORY_400, **ADMIN_ERRORS},
    ),
    destroy=extend_schema(
        tags=[CATEGORIES_TAG],
        summary="Delete a ticket category",
        description=(
            "Only a category that no ticket uses can be deleted; deactivate it otherwise." + READ_ONLY_403 + ADMIN_ONLY
        ),
        responses={
            204: None,
            400: OpenApiResponse(
                description="The category is used by tickets.",
                examples=[OpenApiExample("In use", value={"non_field_errors": [CATEGORY_IN_USE]})],
            ),
            **ADMIN_ERRORS,
        },
    ),
)
class CategoryViewSet(OrganizationScopedMixin, ListModelMixin, CreateModelMixin, DestroyModelMixin, GenericViewSet):
    queryset = Category.objects.order_by("name", "pk")
    serializer_class = CategorySerializer
    permission_classes = [IsOrganizationAdmin, SubscriptionAllowsChanges]
    throttle_scope = "user"
    lookup_url_kwarg = "category_id"
    lookup_value_converter = "int"

    def get_permissions(self):
        # Agents read the list to categorise tickets; changes are admin-only.
        if self.action == "list":
            return [IsOrganizationStaff()]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save(organization=self.organization)

    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def perform_destroy(self, instance):
        # RestrictedError comes from Django's check; IntegrityError from the
        # database if a ticket started using the category meanwhile.
        try:
            with transaction.atomic():
                instance.delete()
        except (RestrictedError, IntegrityError):
            raise business_rule_error(CATEGORY_IN_USE) from None


@extend_schema_view(
    get=extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="List a company's ticket categories",
        description="The organization's active ticket categories, by name, for ticket forms. Not paginated." + PUBLIC,
        responses={200: CategorySummarySerializer(many=True), 404: NOT_FOUND_404, 429: TOO_MANY_REQUESTS_429},
    ),
)
class PublicCategoryListView(OrganizationContextMixin, ListAPIView):
    serializer_class = CategorySummarySerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "user"
    pagination_class = None

    def get_queryset(self):
        return Category.objects.filter(organization=self.organization, is_active=True).order_by("name", "pk")


@extend_schema_view(
    list=extend_schema(
        tags=[STAFF_TICKETS_TAG],
        summary="List tickets",
        description=(
            "The organization's tickets, most recently active first (any change or "
            "comment counts as activity). Paginated (20 per page).\n\n`search` matches "
            "the subject and the customer's first name, last name and email "
            "(all words must match)." + STAFF_ONLY
        ),
        parameters=[StaffTicketFilterSerializer],
        responses={
            200: StaffTicketListSerializer,
            400: OpenApiResponse(
                description="Invalid filter value.",
                examples=[OpenApiExample("Bad status", value={"status": ['"LOST" is not a valid choice.']})],
            ),
            **STAFF_ERRORS,
        },
    ),
    retrieve=extend_schema(
        tags=[STAFF_TICKETS_TAG],
        summary="Get a ticket",
        description=(
            "The ticket with its customer, assignee, public replies, internal notes "
            "and attachment details. Download files from "
            "`tickets/{ticket_number}/attachments/{attachment_id}/`." + STAFF_ONLY
        ),
        responses={200: StaffTicketDetailSerializer, **STAFF_ERRORS},
    ),
    partial_update=extend_schema(
        tags=[STAFF_TICKETS_TAG],
        summary="Update a ticket",
        description=(
            "Change any of `status`, `priority`, `category` and `assigned_to`; staff "
            "can set any status. Other fields can't be changed and are ignored. Each "
            "value that actually changes is recorded in the ticket's history.\n\n"
            "Assignees must be active Company Admins or Support Agents of the "
            "organization, and categories active categories of it." + READ_ONLY_403 + STAFF_ONLY
        ),
        request=StaffTicketUpdateSerializer,
        responses={
            200: StaffTicketDetailSerializer,
            400: OpenApiResponse(
                description="Invalid value.",
                examples=[
                    OpenApiExample(
                        "Not an employee",
                        value={
                            "assigned_to": ["Select an active Company Admin or Support Agent of this organization."]
                        },
                    ),
                ],
            ),
            **STAFF_ERRORS,
        },
    ),
)
class StaffTicketViewSet(OrganizationScopedMixin, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """The organization's ticket queue, for Company Admins and Support Agents."""

    queryset = Ticket.objects.select_related("customer__user", "assigned_to__user", "category").order_by(
        "-updated_at", "-pk"
    )
    permission_classes = [IsOrganizationStaff, SubscriptionAllowsChanges]
    throttle_scope = "user"
    lookup_field = "number"
    lookup_url_kwarg = "ticket_number"
    lookup_value_converter = "int"
    filter_backends = [SearchFilter]
    search_fields = ["subject", "customer__user__first_name", "customer__user__last_name", "customer__user__email"]

    def get_serializer_class(self):
        return StaffTicketListSerializer if self.action == "list" else StaffTicketDetailSerializer

    def get_queryset(self):
        tickets = super().get_queryset()
        if self.action == "list":
            filters = StaffTicketFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            tickets = tickets.filter(**filters.validated_data)
        elif self.action == "retrieve":
            tickets = with_conversation(tickets)
        return tickets

    def partial_update(self, request, *args, **kwargs):
        ticket = self.get_object()
        serializer = StaffTicketUpdateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        services.update_ticket(ticket, request.membership, serializer.validated_data)
        ticket = with_conversation(self.get_queryset()).get(pk=ticket.pk)
        return Response(self.get_serializer(ticket).data)

    @extend_schema(
        methods=["GET"],
        tags=[STAFF_TICKETS_TAG],
        summary="List a ticket's comments",
        description="Public replies and internal notes, oldest first. Paginated (20 per page)." + STAFF_ONLY,
        responses={200: StaffCommentSerializer(many=True), **STAFF_ERRORS},
    )
    @extend_schema(
        methods=["POST"],
        tags=[STAFF_TICKETS_TAG],
        summary="Reply or add an internal note",
        description=(
            "Add a public reply (`is_internal` false, the default) or an internal "
            "note that customers never see. Comments can't be edited or deleted. "
            "Send multipart/form-data to attach up to 5 files." + READ_ONLY_403 + FILES_403 + STAFF_ONLY
        ),
        request={
            "multipart/form-data": StaffCommentCreateSerializer,
            "application/json": StaffCommentCreateSerializer,
        },
        responses={201: StaffCommentSerializer, 400: ATTACHMENT_400, **STAFF_ERRORS},
    )
    @action(detail=True, methods=["get", "post"])
    def comments(self, request, *args, **kwargs):
        ticket = self.get_object()
        if request.method == "POST":
            serializer = StaffCommentCreateSerializer(data=request.data, context=self.get_serializer_context())
            serializer.is_valid(raise_exception=True)
            comment = services.add_comment(ticket, request.membership, **serializer.validated_data)
            return Response(StaffCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

        comments = (
            ticket.comments.select_related("author__user").prefetch_related("attachments").order_by("created_at", "pk")
        )
        page = self.paginate_queryset(comments)
        return self.get_paginated_response(StaffCommentSerializer(page, many=True).data)

    @extend_schema(
        tags=[STAFF_TICKETS_TAG],
        summary="Ticket history",
        description=(
            "Append-only record of the ticket's creation and of every change to its "
            "status, priority, assignee and category, oldest first. Values are kept "
            "as text (status codes, the assignee's email, the category name), so "
            "they stay readable after the related records change. Paginated "
            "(20 per page)." + STAFF_ONLY
        ),
        responses={200: TicketHistorySerializer(many=True), **STAFF_ERRORS},
    )
    @action(detail=True, methods=["get"])
    def history(self, request, *args, **kwargs):
        entries = self.get_object().history.select_related("actor__user").order_by("created_at", "pk")
        page = self.paginate_queryset(entries)
        return self.get_paginated_response(TicketHistorySerializer(page, many=True).data)

    @extend_schema(
        tags=[STAFF_TICKETS_TAG],
        summary="Download an attachment",
        description="Any file on the ticket, including files on internal notes." + STAFF_ONLY,
        responses={(200, "application/octet-stream"): DOWNLOAD_200, **STAFF_ERRORS},
    )
    @action(detail=True, methods=["get"], url_path="attachments/<int:attachment_id>")
    def attachment(self, request, attachment_id, *args, **kwargs):
        return attachment_download(self.get_object().attachments.all(), attachment_id)


@extend_schema_view(
    create=extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Open a ticket",
        description=(
            "Open a ticket as a customer of this organization. Any logged-in user can: "
            "their first ticket creates their customer membership. Staff members of "
            "the organization, and customers whose access was deactivated, get 403. "
            "Status, priority and assignee are set by the organization, never by the "
            "request.\n\nSend multipart/form-data to attach up to 5 files. Limited to "
            "20 tickets per hour per user." + TICKET_LIMIT_403 + FILES_403 + "\n\n**Access:** JWT access token."
        ),
        request={
            "multipart/form-data": CustomerTicketCreateSerializer,
            "application/json": CustomerTicketCreateSerializer,
        },
        responses={
            201: CustomerTicketSerializer,
            400: ATTACHMENT_400,
            **CUSTOMER_ERRORS,
            403: OpenApiResponse(
                response=DetailSerializer,
                description=(
                    "A staff member of this organization, deactivated customer access, or refused by the "
                    "organization's plan."
                ),
                examples=[OpenApiExample("Staff", value={"detail": services.STAFF_CANNOT_SUBMIT}), *PLAN_403_EXAMPLES],
            ),
            404: NOT_FOUND_404,
        },
    ),
    list=extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="List my tickets",
        description=(
            "Your tickets in this organization, most recently active first. "
            "Paginated (20 per page)." + CUSTOMER_ONLY
        ),
        parameters=[CustomerTicketFilterSerializer],
        responses={
            200: CustomerTicketListSerializer,
            400: OpenApiResponse(
                description="Invalid filter value.",
                examples=[OpenApiExample("Bad status", value={"status": ['"LOST" is not a valid choice.']})],
            ),
            **CUSTOMER_ERRORS,
        },
    ),
    retrieve=extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Get my ticket",
        description=(
            "Your ticket with its public replies and their files. Internal notes "
            "are never shown." + CUSTOMER_ONLY
        ),
        responses={200: CustomerTicketSerializer, **CUSTOMER_ERRORS},
    ),
)
class CustomerTicketViewSet(OrganizationContextMixin, CreateModelMixin, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """A customer's own tickets in one organization's support portal."""

    permission_classes = [IsOrganizationCustomer, SubscriptionAllowsChanges]
    lookup_field = "number"
    lookup_url_kwarg = "ticket_number"
    lookup_value_converter = "int"

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_throttles(self):
        self.throttle_scope = "ticket_create" if self.action == "create" else "user"
        return super().get_throttles()

    def get_serializer_class(self):
        if self.action == "create":
            return CustomerTicketCreateSerializer
        return CustomerTicketListSerializer if self.action == "list" else CustomerTicketSerializer

    def get_queryset(self):
        tickets = Ticket.objects.filter(
            organization=self.organization, customer=self.request.membership
        ).select_related("category").order_by("-updated_at", "-pk")
        if self.action == "list":
            filters = CustomerTicketFilterSerializer(data=self.request.query_params.dict())
            filters.is_valid(raise_exception=True)
            tickets = tickets.filter(**filters.validated_data)
        elif self.action == "retrieve":
            tickets = with_conversation(tickets)
        return tickets

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            ticket = services.create_customer_ticket(
                organization=self.organization, user=request.user, **serializer.validated_data
            )
        except services.TicketPermissionError as exc:
            raise PermissionDenied(str(exc)) from None
        return Response(CustomerTicketSerializer(ticket).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Close my ticket",
        description=(
            "Close a ticket that isn't closed yet. Closed tickets can't be reopened." + READ_ONLY_403 + CUSTOMER_ONLY
        ),
        request=None,
        responses={200: CustomerTicketListSerializer, 400: TICKET_STATE_400, **CUSTOMER_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def close(self, request, *args, **kwargs):
        try:
            ticket = services.close_ticket(self.get_object(), request.membership)
        except services.TicketStateError as exc:
            raise business_rule_error(exc) from None
        return Response(CustomerTicketListSerializer(ticket).data)

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Reopen my ticket",
        description=(
            "Put a `RESOLVED` ticket back to `OPEN`. A `CLOSED` ticket can't be "
            "reopened: open a new ticket instead." + READ_ONLY_403 + CUSTOMER_ONLY
        ),
        request=None,
        responses={200: CustomerTicketListSerializer, 400: TICKET_STATE_400, **CUSTOMER_ERRORS},
    )
    @action(detail=True, methods=["post"])
    def reopen(self, request, *args, **kwargs):
        try:
            ticket = services.reopen_ticket(self.get_object(), request.membership)
        except services.TicketStateError as exc:
            raise business_rule_error(exc) from None
        return Response(CustomerTicketListSerializer(ticket).data)

    @extend_schema(
        methods=["GET"],
        tags=[CUSTOMER_TICKETS_TAG],
        summary="List my ticket's replies",
        description="Public replies, oldest first. Paginated (20 per page)." + CUSTOMER_ONLY,
        responses={200: CustomerCommentSerializer(many=True), **CUSTOMER_ERRORS},
    )
    @extend_schema(
        methods=["POST"],
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Reply to my ticket",
        description=(
            "Add a reply. Replying to a ticket that is `WAITING_ON_CUSTOMER` or "
            "`RESOLVED` puts it back to `OPEN`; a `CLOSED` ticket can't get replies "
            "(open a new ticket). Send multipart/form-data to attach up to 5 files."
            + READ_ONLY_403
            + FILES_403
            + CUSTOMER_ONLY
        ),
        request={
            "multipart/form-data": CustomerCommentCreateSerializer,
            "application/json": CustomerCommentCreateSerializer,
        },
        responses={
            201: CustomerCommentSerializer,
            400: OpenApiResponse(
                description="Validation failed, or the ticket is closed.",
                examples=[
                    *ATTACHMENT_400.examples,
                    OpenApiExample("Closed", value={"non_field_errors": [services.TICKET_CLOSED]}),
                ],
            ),
            **CUSTOMER_ERRORS,
        },
    )
    @action(detail=True, methods=["get", "post"])
    def comments(self, request, *args, **kwargs):
        ticket = self.get_object()
        if request.method == "POST":
            serializer = CustomerCommentCreateSerializer(data=request.data, context=self.get_serializer_context())
            serializer.is_valid(raise_exception=True)
            try:
                comment = services.add_comment(ticket, request.membership, **serializer.validated_data)
            except services.TicketStateError as exc:
                raise business_rule_error(exc) from None
            return Response(CustomerCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

        comments = (
            ticket.comments.filter(is_internal=False)
            .select_related("author__user")
            .prefetch_related("attachments")
            .order_by("created_at", "pk")
        )
        page = self.paginate_queryset(comments)
        return self.get_paginated_response(CustomerCommentSerializer(page, many=True).data)

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Download an attachment",
        description=(
            "A file added with your ticket or with a public reply. Files on internal "
            "notes get 404." + CUSTOMER_ONLY
        ),
        responses={(200, "application/octet-stream"): DOWNLOAD_200, **CUSTOMER_ERRORS},
    )
    @action(detail=True, methods=["get"], url_path="attachments/<int:attachment_id>")
    def attachment(self, request, attachment_id, *args, **kwargs):
        visible = self.get_object().attachments.filter(Q(comment__isnull=True) | Q(comment__is_internal=False))
        return attachment_download(visible, attachment_id)


class TicketSubmissionView(OrganizationContextMixin, GenericAPIView):
    serializer_class = TicketSubmissionSerializer
    # Public endpoint: a stale token in the Authorization header must not cause a 401.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "ticket_submission"

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Request a ticket without an account",
        description=(
            "For visitors who aren't logged in. The request is stored and a "
            "confirmation link (valid 24 hours) is emailed to `email`; no account, "
            "membership or ticket is created until the link is confirmed at "
            "`ticket-submissions/confirm/`. Files can't be attached here.\n\n"
            "The response is always the same 202, so it reveals nothing about the "
            "email address. Each address can have at most 3 unconfirmed requests per "
            "organization at a time; further ones are silently dropped. Limited to "
            "5 requests per hour per IP address." + TICKET_LIMIT_403 + PUBLIC
        ),
        responses={
            202: OpenApiResponse(
                response=DetailSerializer,
                description="Request received (or silently dropped).",
                examples=[OpenApiExample("Received", value={"detail": SUBMISSION_RECEIVED})],
            ),
            400: OpenApiResponse(
                description="Validation failed. Errors are keyed by field name.",
                examples=[
                    OpenApiExample("Bad email", value={"email": ["Enter a valid email address."]}),
                    OpenApiExample(
                        "Bad category",
                        value={"category": ["Select an active category of this organization."]},
                    ),
                ],
            ),
            403: OpenApiResponse(
                response=DetailSerializer,
                description="The organization can't accept new tickets now.",
                examples=PLAN_403_EXAMPLES,
            ),
            404: NOT_FOUND_404,
            429: TOO_MANY_REQUESTS_429,
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.submit_ticket_request(organization=self.organization, **serializer.validated_data)
        return Response({"detail": SUBMISSION_RECEIVED}, status=status.HTTP_202_ACCEPTED)


@method_decorator(sensitive_post_parameters("token"), name="dispatch")
class TicketSubmissionCheckView(OrganizationContextMixin, GenericAPIView):
    serializer_class = TicketSubmissionCheckSerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "link_check"

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Check a ticket request confirmation link",
        description=(
            "Whether the `token` from a visitor's confirmation email can still be confirmed, so the page can "
            "say so before asking for a password. Nothing is changed. No JWT is needed. Limited to 30 checks "
            "per hour per IP address."
        ),
        responses={
            204: OpenApiResponse(description="The request can still be confirmed."),
            400: OpenApiResponse(
                description="Invalid, expired or already confirmed token.",
                examples=[OpenApiExample("Expired", value={"token": ["This confirmation link has expired."]})],
            ),
            404: NOT_FOUND_404,
            429: TOO_MANY_REQUESTS_429,
        },
    )
    def post(self, request, *args, **kwargs):
        self.get_serializer(data=request.data).is_valid(raise_exception=True)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(sensitive_post_parameters("token", "password", "confirm_password"), name="dispatch")
class TicketSubmissionConfirmView(OrganizationContextMixin, GenericAPIView):
    serializer_class = TicketSubmissionConfirmSerializer
    # JWT authentication stays on: a valid token selects the existing-account
    # flow, no token the new-account flow.
    permission_classes = [AllowAny]
    throttle_scope = "ticket_submission_confirm"

    @extend_schema(
        tags=[CUSTOMER_TICKETS_TAG],
        summary="Confirm a ticket request",
        description=(
            "Create the ticket from a visitor's request with the `token` from the "
            "confirmation email.\n\n"
            "- **New to DeskFlow:** send no JWT, plus `password` and "
            "`confirm_password`. An active account (with the name and email from "
            "the request) and a customer membership are created. Log in afterwards "
            "at `/api/v1/auth/login/`.\n"
            "- **Existing account:** the email already has an account, so log in "
            "and send its JWT access token with only `token`. The customer "
            "membership is created if needed; other memberships are unchanged. "
            "Staff members of the organization and deactivated customers get 403.\n\n"
            "Links expire after 24 hours and work only once. Inactive accounts are "
            "never activated here. Limited to 10 attempts per hour per IP address "
            "(per user with a JWT)." + TICKET_LIMIT_403
        ),
        responses={
            201: OpenApiResponse(response=CustomerTicketSerializer, description="Ticket created."),
            400: OpenApiResponse(
                description=(
                    "Invalid, expired or used token; missing or weak password; the "
                    "email already has an account (log in instead)."
                ),
                examples=[
                    OpenApiExample("Expired", value={"token": ["This confirmation link has expired."]}),
                    OpenApiExample(
                        "Used", value={"token": ["This request has already been confirmed."]}
                    ),
                    OpenApiExample(
                        "Existing account", value={"non_field_errors": [services.ACCOUNT_EXISTS]}
                    ),
                ],
            ),
            401: NOT_AUTHENTICATED_401,
            403: OpenApiResponse(
                response=DetailSerializer,
                description=(
                    "The logged-in account's email isn't the request's, or it is a "
                    "staff member or deactivated customer of the organization, or the "
                    "organization can't accept new tickets now."
                ),
                examples=[
                    OpenApiExample(
                        "Different account",
                        value={"detail": "This request was made with a different email address."},
                    ),
                    *PLAN_403_EXAMPLES,
                ],
            ),
            404: NOT_FOUND_404,
            429: TOO_MANY_REQUESTS_429,
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = serializer.save()
        return Response(CustomerTicketSerializer(ticket).data, status=status.HTTP_201_CREATED)
