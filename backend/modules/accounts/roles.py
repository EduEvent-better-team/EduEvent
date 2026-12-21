from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import models


class RoleName(models.TextChoices):
    """Roles of EduEvent. Each role is stored as a Django group with the same name."""

    PARTICIPANT = "Participant", "Participant"
    ORGANISER = "Organiser", "Organiser"
    ADMINISTRATOR = "Administrator", "Administrator"


# Permissions of each role ("app_label.codename").
# Other modules add their permissions here and run `manage.py setup_roles`.
ROLE_PERMISSIONS = {
    RoleName.PARTICIPANT: [],
    RoleName.ORGANISER: [
        # C2 Events and communication (docs/events.md)
        "events.view_event",
        "events.add_event",
        "events.change_event",
        "events.publish_event",
        "events.cancel_event",
    ],
    RoleName.ADMINISTRATOR: [
        # C2 Events and communication: category management (docs/events.md)
        "events.view_category",
        "events.add_category",
        "events.change_category",
        "events.delete_category",
        # C1 Accounts and permissions
        "accounts.manage_users",
        "accounts.view_sitesettings",
        "accounts.change_sitesettings",
    ],
}


def _permission(app_label, codename):
    from django.contrib.auth.models import Permission

    return Permission.objects.filter(
        content_type__app_label=app_label, codename=codename
    ).first()


def ensure_roles(verbosity=0):
    """Create the role groups and add their permissions. Safe to run many times.

    Returns the permissions that do not exist yet (for example, when the module
    that defines them is not installed).
    """
    from django.contrib.auth.models import Group

    # Permissions are created after migrate, so create them here to not depend
    # on the order of INSTALLED_APPS.
    for app_config in global_apps.get_app_configs():
        create_permissions(app_config, verbosity=0)

    missing = []
    for role, permission_names in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=role.value)
        found = []
        for name in permission_names:
            app_label, codename = name.split(".", 1)
            permission = _permission(app_label, codename)
            if permission is None:
                missing.append(name)
            else:
                found.append(permission)
        group.permissions.add(*found)
    if missing and verbosity:
        print("Missing permissions (module not installed?):", ", ".join(missing))
    return missing


def role_group(role):
    from django.contrib.auth.models import Group

    return Group.objects.get_or_create(name=RoleName(role).value)[0]
