from django.contrib.auth import login, logout
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .interfaces import IUserContext
from .models import SiteSettings, User, account_user
from .roles import RoleName


def _active_administrators():
    return User.objects.filter(is_active=True, groups__name=RoleName.ADMINISTRATOR.value)


def _is_last_active_administrator(user):
    return user.has_role(RoleName.ADMINISTRATOR) and not _active_administrators().exclude(pk=user.pk).exists()


class AccountService:
    """Logic of the C1 use cases UC1-UC10."""

    @transaction.atomic
    def register(self, form):
        """UC1. Create an active account with the Participant role."""
        data = form.cleaned_data
        user = User(
            username=data["email"],
            email=data["email"],
            first_name=data["first_name"].strip(),
            last_name=data["last_name"].strip(),
        )
        user.set_password(data["password"])
        user.save()
        user.set_roles([RoleName.PARTICIPANT])
        return user

    def log_in(self, request, form):
        """UC2. The form has already checked the e-mail, password and activity."""
        user = form.get_user()
        if user is None or not user.is_active:
            return False
        login(request, user)
        return True

    def log_out(self, request):
        """UC3."""
        logout(request)

    @transaction.atomic
    def update_profile(self, user, form):
        """UC4. The e-mail address is also the username."""
        user = form.save(commit=False)
        user.username = user.email
        user.save()
        return user

    def change_password(self, user, form):
        """UC5. The form checks the old password and the password validators."""
        return form.save()

    @transaction.atomic
    def delete_account(self, user):
        """UC6. Records of other components refer to the user, so the account
        is deactivated instead of removed."""
        user = account_user(user)
        if _is_last_active_administrator(user):
            raise ValidationError(
                "You are the last active administrator. Give the Administrator role "
                "to another user before you delete your account."
            )
        user.deactivate()

    def list_users(self, query=""):
        """UC7. Optional search by name or e-mail."""
        users = User.objects.order_by("last_name", "first_name", "email", "pk")
        query = (query or "").strip()
        if query:
            users = users.filter(
                Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(email__icontains=query)
            )
        return users

    @transaction.atomic
    def update_user(self, user, form, *, admin):
        """UC8. An administrator edits the data of an account or deactivates it.

        ``admin`` is the administrator who makes the change (needed for the
        rule that nobody can deactivate their own account)."""
        if not form.cleaned_data["is_active"]:
            if admin.pk == user.pk:
                raise ValidationError("You cannot deactivate your own account here.")
            if _is_last_active_administrator(account_user(user)):
                raise ValidationError("The last active administrator cannot be deactivated.")
        user = form.save(commit=False)
        user.username = user.email
        user.save()
        return user

    @transaction.atomic
    def assign_roles(self, admin, user, roles):
        """UC9. Return False when an administrator tries to remove their own
        Administrator role; otherwise set the roles (Participant is always kept)."""
        roles = {RoleName(role) for role in roles} | {RoleName.PARTICIPANT}
        if admin.pk == user.pk and RoleName.ADMINISTRATOR not in roles:
            return False
        account_user(user).set_roles(roles)
        return True

    def update_settings(self, form):
        """UC10."""
        return form.save()


class UserContextService(IUserContext):
    """UC11. Implementation of IUserContext for components C2-C5."""

    def get_user_id(self, request):
        user = getattr(request, "user", None)
        return user.pk if user is not None and user.is_authenticated else None

    def is_authenticated(self, request):
        user = getattr(request, "user", None)
        return bool(user is not None and user.is_authenticated)

    def _active_user(self, user_id):
        if user_id is None:
            return None
        return User.objects.filter(pk=user_id, is_active=True).first()

    def get_roles(self, user_id):
        user = self._active_user(user_id)
        return user.get_roles() if user else []

    def has_role(self, user_id, role):
        user = self._active_user(user_id)
        return bool(user and user.has_role(role))

    def get_display_name(self, user_id):
        user = User.objects.filter(pk=user_id).first() if user_id is not None else None
        return user.get_display_name() if user else ""


def site_settings():
    return SiteSettings.load()
