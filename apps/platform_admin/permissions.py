from rest_framework.permissions import SAFE_METHODS, BasePermission

from . import access


class IsPlatformAdmin(BasePermission):
    """
    DeskFlow's own administrators: active superusers, created with
    `manage.py createsuperuser` or in the Django admin, never through the API.

    is_staff alone (Django admin access) is not enough. Platform access
    doesn't need an organisation membership and gives no tenant access: the
    organisation endpoints still check the membership only.
    """

    message = "Only DeskFlow platform administrators can do this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


class SubscriptionAllowsChanges(BasePermission):
    """
    Reading is always allowed; changes need a subscription that is still in
    effect (see access.py). List it after the membership permission, so
    non-members get that error instead.
    """

    message = access.READ_ONLY

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or access.allows_changes(request.organization.pk)
