from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

from .managers import UserManager


class User(AbstractUser):
    """
    The single user model for everyone who signs in to DeskFlow.

    Platform admins, support agents and customers are all ``User`` rows.
    What a person may do inside an organisation is decided by their
    organisation membership (added in Module 02), not by a separate user type.

    Inherited from AbstractUser and kept: password, first_name, last_name,
    is_active, is_staff, is_superuser, groups, user_permissions, last_login
    and date_joined.
    """

    # Remove the inherited username field: email is the login identifier.
    username = None
    email = models.EmailField(_("email address"), unique=True)

    USERNAME_FIELD = "email"
    # Fields createsuperuser asks for besides USERNAME_FIELD and password.
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email
