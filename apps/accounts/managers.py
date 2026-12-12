from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    """
    Manager for DeskFlow's User model, which signs in with an email address
    instead of a username.
    """

    # Makes the manager available inside data migrations.
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        """
        Lower-case the whole address so that 'Jane@Example.com' and
        'jane@example.com' can never become two separate accounts.
        """
        return super().normalize_email(email).lower()

    def get_by_natural_key(self, email):
        """Find a user by email regardless of letter case (used at login)."""
        return self.get(**{self.model.USERNAME_FIELD: self.normalize_email(email)})

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")

        user = self.model(email=self.normalize_email(email), **extra_fields)
        # set_password() hashes the password with Django's PASSWORD_HASHERS
        # (PBKDF2-SHA256 by default). A password of None stores an unusable
        # password, so the account cannot sign in until one is set.
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """Create a regular user with no staff or superuser rights."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Create a user with full access to the Django admin."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)
