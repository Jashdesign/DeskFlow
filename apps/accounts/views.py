from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.generics import GenericAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView as SimpleJWTTokenRefreshView

from .serializers import (
    CurrentUserSerializer,
    DetailSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    TokenRefreshSerializer,
)

AUTH_TAG = "auth"

INVALID_TOKEN_401 = OpenApiResponse(
    response=DetailSerializer,
    description="The refresh token is invalid, expired, blacklisted, or its user "
    "no longer exists or is inactive.",
    examples=[
        OpenApiExample(
            "Blacklisted token",
            value={"detail": "Token is blacklisted", "code": "token_not_valid"},
        ),
    ],
)

NOT_AUTHENTICATED_401 = OpenApiResponse(
    response=DetailSerializer,
    description="Missing, invalid or expired access token.",
    examples=[
        OpenApiExample(
            "No token",
            value={"detail": "Authentication credentials were not provided."},
        ),
    ],
)

TOO_MANY_REQUESTS_429 = OpenApiResponse(
    response=DetailSerializer,
    description="Rate limit exceeded. The `Retry-After` header gives the wait in seconds.",
    examples=[
        OpenApiExample(
            "Throttled",
            value={"detail": "Request was throttled. Expected available in 42 seconds."},
        ),
    ],
)


@extend_schema_view(
    post=extend_schema(
        tags=[AUTH_TAG],
        summary="Log in",
        description=(
            "Authenticate with email and password and receive a JWT pair.\n\n"
            "- `access`: send as `Authorization: Bearer <access>`; valid 15 minutes.\n"
            "- `refresh`: exchange at `/api/v1/auth/refresh/`; valid 1 day.\n\n"
            "Email matching ignores letter case. Wrong password, unknown email and "
            "inactive account all return the same 401 response."
        ),
        responses={
            200: OpenApiResponse(
                response=TokenObtainPairSerializer,
                description="Credentials accepted; token pair returned.",
            ),
            400: OpenApiResponse(description="`email` or `password` missing."),
            401: OpenApiResponse(
                response=DetailSerializer,
                description="Invalid credentials or inactive account.",
                examples=[
                    OpenApiExample(
                        "Invalid credentials",
                        value={"detail": "No active account found with the given credentials"},
                    ),
                ],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
class LoginView(TokenObtainPairView):
    """Simple JWT's login view, with DeskFlow's rate limit and API documentation."""

    throttle_scope = "login"


@extend_schema_view(
    post=extend_schema(
        tags=[AUTH_TAG],
        summary="Refresh tokens",
        description=(
            "Exchange a refresh token for a new access token **and** a new refresh "
            "token (rotation). The submitted refresh token is blacklisted.\n\n"
            "For 30 seconds after a rotation, the old token is accepted again while "
            "the token that replaced it has not been used, and it gets that same "
            "replacement with a new access token: a page reloaded while its refresh "
            "was in flight never stored the replacement, and two tabs of one session "
            "can refresh at the same moment. Using the replacement, logging out or "
            "resetting the password ends this grace period."
        ),
        responses={
            200: OpenApiResponse(
                response=TokenRefreshSerializer,
                description="New access and refresh tokens.",
            ),
            400: OpenApiResponse(description="`refresh` missing."),
            401: INVALID_TOKEN_401,
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
class RefreshView(SimpleJWTTokenRefreshView):
    """Simple JWT's refresh view, using DeskFlow's TokenRefreshSerializer."""

    serializer_class = TokenRefreshSerializer
    throttle_scope = "token_refresh"


class LogoutView(GenericAPIView):
    serializer_class = LogoutSerializer
    permission_classes = [IsAuthenticated]
    throttle_scope = "logout"

    @extend_schema(
        tags=[AUTH_TAG],
        summary="Log out",
        description=(
            "Blacklist the given refresh token so it can no longer be used to get "
            "new access tokens. Requires a valid access token, and the refresh "
            "token must belong to the same user.\n\n"
            "**Note:** access tokens that were already issued stay valid until "
            "they expire (at most 15 minutes). Clients should delete both tokens "
            "on logout."
        ),
        responses={
            200: OpenApiResponse(
                response=DetailSerializer,
                description="Refresh token blacklisted.",
                examples=[OpenApiExample("Logged out", value={"detail": "Successfully logged out."})],
            ),
            400: OpenApiResponse(
                description="`refresh` missing, invalid, expired, already blacklisted "
                "or not a refresh token.",
                examples=[
                    OpenApiExample("Already blacklisted", value={"refresh": ["Token is blacklisted"]}),
                ],
            ),
            401: NOT_AUTHENTICATED_401,
            403: OpenApiResponse(
                response=DetailSerializer,
                description="The refresh token belongs to another user.",
                examples=[
                    OpenApiExample(
                        "Not your token",
                        value={"detail": "This refresh token does not belong to you."},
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
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class PasswordResetRequestView(GenericAPIView):
    serializer_class = PasswordResetRequestSerializer
    # No authentication classes: a stale token in the client's Authorization
    # header must not turn this public endpoint into a 401.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    SUCCESS_MESSAGE = (
        "If an account exists for this email address, a password reset link has been sent."
    )

    @extend_schema(
        tags=[AUTH_TAG],
        summary="Request a password reset",
        description=(
            "Send a password-reset link to the given email address. The response is "
            "the same whether or not an account exists, so it can't be used to "
            "discover registered emails. The link contains a `uid` and a `token`, "
            "is valid for 1 hour and works only once."
        ),
        responses={
            200: OpenApiResponse(
                response=DetailSerializer,
                description="Request accepted (always the same message).",
                examples=[OpenApiExample("Generic response", value={"detail": SUCCESS_MESSAGE})],
            ),
            400: OpenApiResponse(
                description="`email` missing or not a valid email address.",
                examples=[OpenApiExample("Invalid email", value={"email": ["Enter a valid email address."]})],
            ),
            429: TOO_MANY_REQUESTS_429,
        },
    )
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": self.SUCCESS_MESSAGE}, status=status.HTTP_200_OK)


class PasswordResetConfirmView(GenericAPIView):
    serializer_class = PasswordResetConfirmSerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "password_reset_confirm"

    @extend_schema(
        tags=[AUTH_TAG],
        summary="Confirm a password reset",
        description=(
            "Set a new password using the `uid` and `token` from the reset link. "
            "The new password must pass Django's password validators. On success "
            "the token stops working, and all of the user's refresh tokens are "
            "revoked (they must log in again everywhere)."
        ),
        responses={
            200: OpenApiResponse(
                response=DetailSerializer,
                description="Password changed.",
                examples=[
                    OpenApiExample(
                        "Password changed",
                        value={"detail": "Your password has been reset. You can now log in."},
                    ),
                ],
            ),
            400: OpenApiResponse(
                description="Invalid or expired link, or the new password was rejected.",
                examples=[
                    OpenApiExample(
                        "Invalid or expired link",
                        value={"non_field_errors": ["The password reset link is invalid or has expired."]},
                    ),
                    OpenApiExample(
                        "Weak password",
                        value={
                            "new_password": [
                                "This password is too short. It must contain at least 8 characters.",
                                "This password is too common.",
                            ]
                        },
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
            {"detail": "Your password has been reset. You can now log in."},
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    get=extend_schema(
        tags=[AUTH_TAG],
        summary="Current user",
        description="Profile of the user who owns the access token.",
        responses={
            200: CurrentUserSerializer,
            401: NOT_AUTHENTICATED_401,
            429: TOO_MANY_REQUESTS_429,
        },
    ),
)
class CurrentUserView(RetrieveAPIView):
    serializer_class = CurrentUserSerializer
    permission_classes = [IsAuthenticated]
    throttle_scope = "user"

    def get_object(self):
        # Always the authenticated user; never looked up from request input.
        return self.request.user
