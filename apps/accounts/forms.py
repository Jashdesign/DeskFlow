from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from .models import User


class UserAdminCreationForm(AdminUserCreationForm):
    """Admin 'Add user' form: asks for an email instead of a username."""

    class Meta:
        model = User
        fields = ("email",)


class UserAdminChangeForm(UserChangeForm):
    """Admin 'Change user' form bound to DeskFlow's User model."""

    class Meta:
        model = User
        fields = "__all__"
