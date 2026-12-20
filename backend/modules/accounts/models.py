from django.contrib.auth.models import User as AuthUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .roles import RoleName, role_group


class User(AuthUser):
    """EduEvent user account.

    A proxy of Django's built-in user (``settings.AUTH_USER_MODEL`` stays
    ``auth.User``), so other modules keep their foreign keys and no table
    changes. It only adds the role and activation operations of C1.
    """

    class Meta:
        proxy = True
        verbose_name = "user account"
        verbose_name_plural = "user accounts"

    def get_roles(self):
        names = set(self.groups.values_list("name", flat=True))
        return [role for role in RoleName if role.value in names]

    def has_role(self, role):
        return self.groups.filter(name=RoleName(role).value).exists()

    def set_roles(self, roles):
        """Replace the user's roles. Participant is always kept."""
        wanted = {RoleName(role) for role in roles} | {RoleName.PARTICIPANT}
        for role in RoleName:
            group = role_group(role)
            if role in wanted:
                self.groups.add(group)
            else:
                self.groups.remove(group)
        is_staff = RoleName.ADMINISTRATOR in wanted or self.is_superuser
        if self.is_staff != is_staff:
            self.is_staff = is_staff
            self.save(update_fields=["is_staff"])

    def get_display_name(self):
        return self.get_full_name() or self.email or self.username

    def activate(self):
        self.is_active = True
        self.save(update_fields=["is_active"])

    def deactivate(self):
        self.is_active = False
        self.save(update_fields=["is_active"])


class SiteSettings(models.Model):
    """Basic application settings. The table has exactly one row (pk = 1)."""

    site_name = models.CharField(max_length=100, default="EduEvent")
    contact_email = models.EmailField(blank=True)
    items_per_page = models.PositiveSmallIntegerField(
        default=25,
        validators=[MinValueValidator(5), MaxValueValidator(100)],
        help_text="Number of rows on paged lists, from 5 to 100.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"
        permissions = [("manage_users", "Can manage user accounts and roles")]

    def __str__(self):
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


def account_user(user):
    """Return the C1 ``User`` for any user object (for example ``request.user``)."""
    if isinstance(user, User):
        return user
    return User.objects.get(pk=user.pk)
