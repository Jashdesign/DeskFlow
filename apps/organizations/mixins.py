from rest_framework.exceptions import NotFound

from .models import Organization


class OrganizationContextMixin:
    """
    Identifies which organisation a tenant-specific request belongs to.

    The active Organization is looked up from the slug in the URL and stored as
    ``request.organization`` and ``self.organization`` before authentication
    and permission checks run.

    This is identification only, NOT access control. Slugs are public (they
    appear in portal URLs), so anyone gets the same context. Views must still
    authenticate the user and check their membership and role before
    returning private data.

    Put the mixin before the DRF view class, and filter by the organisation:

        class TicketListView(OrganizationContextMixin, ListAPIView):
            def get_queryset(self):
                return Ticket.objects.filter(organization=self.organization)
    """

    organization_url_kwarg = "organization_slug"

    def initial(self, request, *args, **kwargs):
        self.organization = request.organization = self.get_organization()
        super().initial(request, *args, **kwargs)

    def get_organization_slug(self):
        # The one place that knows where the slug comes from. Subdomain-based
        # portals can override it to read the slug from the request host.
        return self.kwargs[self.organization_url_kwarg]

    def get_organization(self):
        # Unknown and inactive organisations get the same 404, so the response
        # doesn't reveal whether a deactivated organisation exists.
        try:
            return Organization.objects.get(slug=self.get_organization_slug(), is_active=True)
        except Organization.DoesNotExist:
            raise NotFound("Organization not found.") from None


class OrganizationScopedMixin(OrganizationContextMixin):
    """
    Organisation context plus a queryset limited to the current organisation.

    Set ``queryset`` to a model with an ``organization`` foreign key. List and
    detail endpoints then only ever see that organisation's rows, so an ID
    from another organisation gets a 404. Views that override get_queryset()
    must build on super().get_queryset() to keep the filter.
    """

    def get_queryset(self):
        return super().get_queryset().filter(organization=self.organization)
