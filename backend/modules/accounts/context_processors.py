from django.utils.functional import SimpleLazyObject, cached_property

from .roles import RoleName


class CurrentUserContext:
    """Template view of IUserContext, available as ``user_context`` (base.html)."""

    def __init__(self, user):
        self._user = user

    @property
    def is_authenticated(self):
        return bool(self._user is not None and self._user.is_authenticated)

    @cached_property
    def roles(self):
        if not self.is_authenticated or not self._user.is_active:
            return []
        names = set(self._user.groups.values_list("name", flat=True))
        return [role for role in RoleName if role.value in names]

    @property
    def is_participant(self):
        return RoleName.PARTICIPANT in self.roles

    @property
    def is_organiser(self):
        return RoleName.ORGANISER in self.roles

    @property
    def is_administrator(self):
        return RoleName.ADMINISTRATOR in self.roles

    @property
    def display_name(self):
        if not self.is_authenticated:
            return ""
        return self._user.get_full_name() or self._user.email or self._user.username


def user_context(request):
    return {
        "user_context": SimpleLazyObject(
            lambda: CurrentUserContext(getattr(request, "user", None))
        )
    }
