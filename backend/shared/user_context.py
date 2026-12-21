from typing import Protocol

from django.http import HttpRequest


class IUserContext(Protocol):
    """Interface of component C1 (Accounts and permissions) for C2-C5.

    Roles are the names "Participant", "Organiser" and "Administrator"
    (``backend.modules.accounts.roles.RoleName`` is a str enum with these values).
    Inside a view, ``request.user`` also gives the identity and Django
    permissions (``user.has_perm``). The implementation is
    ``backend.modules.accounts.services.UserContextService``.
    """

    def get_user_id(self, request: HttpRequest) -> int | None: ...

    def is_authenticated(self, request: HttpRequest) -> bool: ...

    def get_roles(self, user_id: int) -> list[str]: ...

    def has_role(self, user_id: int, role: str) -> bool: ...

    def get_display_name(self, user_id: int) -> str: ...
