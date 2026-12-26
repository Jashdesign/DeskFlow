from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

SLUG_MAX_LENGTH = 50
FALLBACK_SLUG = "organization"
# Never generated, because they would clash with fixed routes under
# /api/v1/organizations/ (register/, verify-email/) or with platform host names
# (app.<domain> is the staff portal) once portals move to subdomains.
RESERVED_SLUGS = frozenset({"admin", "api", "app", "register", "verify-email", "www"})


class Organization(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=SLUG_MAX_LENGTH, unique=True, editable=False)
    email = models.EmailField()
    contact_number = models.CharField(max_length=30, blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    @property
    def portal_url(self) -> str:
        return settings.ORGANIZATION_PORTAL_URL.format(slug=self.slug)

    def save(self, *args, **kwargs):
        # The slug is generated once. Renaming an organisation keeps it, so
        # existing links and references don't break.
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        """
        Build an ASCII slug from the name, adding -2, -3, ... when the slug is
        taken or reserved.

        Two concurrent saves can still pick the same slug; the unique
        constraint then raises IntegrityError, which the registration service
        will handle by retrying.
        """
        base = slugify(self.name)[:SLUG_MAX_LENGTH].strip("-") or FALLBACK_SLUG
        slug = base
        suffix = 2
        while slug in RESERVED_SLUGS or Organization.objects.filter(slug=slug).exists():
            ending = f"-{suffix}"
            slug = base[: SLUG_MAX_LENGTH - len(ending)].rstrip("-") + ending
            suffix += 1
        return slug


class MembershipRole(models.TextChoices):
    """
    Organisation-level roles. Platform Admins are active superusers
    (User.is_superuser; see apps.platform_admin.permissions), so there is
    deliberately no SUPER_ADMIN here.
    """

    ADMIN = "ADMIN", "Company Admin"
    AGENT = "AGENT", "Support Agent"
    CUSTOMER = "CUSTOMER", "Customer"


# Employees (staff) of an organisation, as opposed to its customers. Only these
# roles can be given through invitations and employee management.
EMPLOYEE_ROLES = [MembershipRole.ADMIN, MembershipRole.AGENT]
EMPLOYEE_ROLE_CHOICES = [(role.value, role.label) for role in EMPLOYEE_ROLES]


class Membership(models.Model):
    """A user's role inside one organisation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=20, choices=MembershipRole.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "organization"],
                name="unique_membership_per_user_and_organization",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=MembershipRole.values),
                name="membership_role_valid",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.organization} ({self.get_role_display()})"


class InvitationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    ACCEPTED = "ACCEPTED", "Accepted"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"


class InvitationQuerySet(models.QuerySet):
    def expire_overdue(self):
        """
        Store EXPIRED on pending invitations whose expiry time has passed.

        Expiry is decided by expires_at; this only keeps the stored status in
        step with it for listing and for the one-pending-invitation rule.
        """
        now = timezone.now()
        return self.filter(status=InvitationStatus.PENDING, expires_at__lte=now).update(
            status=InvitationStatus.EXPIRED, updated_at=now
        )


class Invitation(models.Model):
    """
    An invitation for someone to join an organisation as an employee.

    Only a SHA-256 digest of the token is stored. The token itself exists only
    in the invitation email, so a database leak doesn't expose usable links.
    """

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    email = models.EmailField()
    role = models.CharField(max_length=20, choices=EMPLOYEE_ROLE_CHOICES)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_invitations",
    )
    token_digest = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=20, choices=InvitationStatus.choices, default=InvitationStatus.PENDING
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = InvitationQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=models.Q(status=InvitationStatus.PENDING),
                name="unique_pending_invitation_per_email_and_organization",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=EMPLOYEE_ROLES),
                name="invitation_role_is_employee_role",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=InvitationStatus.values),
                name="invitation_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.email} - {self.organization} ({self.get_status_display()})"

    @property
    def is_expired(self):
        return self.status == InvitationStatus.EXPIRED or (
            self.status == InvitationStatus.PENDING and self.expires_at <= timezone.now()
        )
