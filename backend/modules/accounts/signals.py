from django.contrib.auth.models import User as AuthUser
from django.db.models.signals import post_migrate, post_save

from .roles import RoleName, ensure_roles, role_group


def create_roles_after_migrate(sender, verbosity=1, **kwargs):
    ensure_roles(verbosity=verbosity > 1)


def give_default_roles(sender, instance, created, raw=False, **kwargs):
    """Every new account gets Participant; a superuser also gets Administrator."""
    if not created or raw:
        return
    instance.groups.add(role_group(RoleName.PARTICIPANT))
    if instance.is_superuser:
        instance.groups.add(role_group(RoleName.ADMINISTRATOR))


def connect(app_config):
    from .models import User

    post_migrate.connect(
        create_roles_after_migrate, sender=app_config, dispatch_uid="accounts_create_roles"
    )
    for model in (AuthUser, User):
        post_save.connect(
            give_default_roles, sender=model, dispatch_uid=f"accounts_default_roles_{model.__name__}"
        )
