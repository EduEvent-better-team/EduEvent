from django.core.management.base import BaseCommand

from backend.modules.accounts.models import User
from backend.modules.accounts.roles import RoleName, ensure_roles


DEMO_ACCOUNTS = [
    ("admin@eduevent.local", "Ada", "Admin", [RoleName.ADMINISTRATOR]),
    ("organiser@eduevent.local", "Olga", "Organiser", [RoleName.ORGANISER]),
    ("participant@eduevent.local", "Piotr", "Participant", []),
]


class Command(BaseCommand):
    help = "Create demo accounts for every role (local development only)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="EduEvent-demo-2026")

    def handle(self, *args, **options):
        ensure_roles()
        for email, first_name, last_name, roles in DEMO_ACCOUNTS:
            user, created = User.objects.get_or_create(
                username=email,
                defaults={"email": email, "first_name": first_name, "last_name": last_name},
            )
            user.set_password(options["password"])
            user.is_active = True
            user.save()
            user.set_roles(roles)
            state = "created" if created else "updated"
            names = ", ".join(role.value for role in user.get_roles())
            self.stdout.write(f"{email} ({names}) {state}")
        self.stdout.write(self.style.SUCCESS(f"Password for all demo accounts: {options['password']}"))
