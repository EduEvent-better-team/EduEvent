from django.core.management.base import BaseCommand

from backend.modules.accounts.roles import ROLE_PERMISSIONS, ensure_roles


class Command(BaseCommand):
    help = "Create the role groups (Participant, Organiser, Administrator) and add their permissions."

    def handle(self, *args, **options):
        missing = ensure_roles()
        for role, permissions in ROLE_PERMISSIONS.items():
            self.stdout.write(f"{role.value}: {len(permissions)} permission(s)")
        if missing:
            self.stdout.write(self.style.WARNING("Not found (module not installed?): " + ", ".join(missing)))
        self.stdout.write(self.style.SUCCESS("Roles are up to date."))
