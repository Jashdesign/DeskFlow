"""
Organisation-level permissions for views that use OrganizationContextMixin.

They check the user's Membership in request.organization only. Platform
staff and superusers (User.is_staff / is_superuser) get no tenant access from
those flags; they need a membership like anyone else.
"""

from rest_framework.permissions import BasePermission

from .models import Membership, MembershipRole


def get_membership(request):
    """
    The user's active membership in request.organization, or None.

    Looked up once per request and cached as request.membership, so several
    permission checks (and the view itself) share one query.
    """
    if not hasattr(request, "membership"):
        organization = getattr(request, "organization", None)
        request.membership = None
        if organization is not None and request.user.is_authenticated:
            request.membership = Membership.objects.filter(
                user=request.user, organization=organization, is_active=True
            ).first()
    return request.membership


class IsOrganizationMember(BasePermission):
    """Any active member of the current organisation, in any role."""

    roles = (MembershipRole.ADMIN, MembershipRole.AGENT, MembershipRole.CUSTOMER)

    def has_permission(self, request, view):
        membership = get_membership(request)
        if membership is None:
            self.message = "You are not an active member of this organization."
            return False
        return membership.role in self.roles

    def has_object_permission(self, request, view, obj):
        # Defence in depth: tenant querysets are already filtered by
        # organisation, so this only fails if a view forgot to scope one.
        return obj.organization_id == request.organization.pk


class IsOrganizationStaff(IsOrganizationMember):
    """Company Admins and Support Agents."""

    roles = (MembershipRole.ADMIN, MembershipRole.AGENT)


class IsOrganizationAdmin(IsOrganizationMember):
    roles = (MembershipRole.ADMIN,)


class IsOrganizationAgent(IsOrganizationMember):
    """Support Agents only. Use IsOrganizationStaff to let admins in as well."""

    roles = (MembershipRole.AGENT,)


class IsOrganizationCustomer(IsOrganizationMember):
    roles = (MembershipRole.CUSTOMER,)
